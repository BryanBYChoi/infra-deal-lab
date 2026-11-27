"""해상풍력 프로젝트 파이낸스(PF) 재무모델 — 계산 엔진.

연 단위(annual) 모델이며, 모든 금액 단위는 억원(KRW 100m)입니다.
부호 규칙: 현금 유입 +, 현금 유출 − (CAPEX, OPEX, 이자, 원금상환, 세금은 음수).

핵심 로직
1) 발전량 → 매출(고정가격계약 기간 + 계약 종료 후 시장가격)
2) OPEX·보험료 → EBITDA → 법인세(결손금 이월 반영) → CFADS
3) 부채 규모 산정(Debt sizing): 목표 DSCR 기준 원리금 조각화(sculpting)
   - 부채 = min( PV(CFADS ÷ 목표DSCR, 대출금리), CAPEX × 최대 차입비율 )
   - 차입비율 한도가 걸리면 같은 모양으로 원리금을 축소(DSCR은 목표보다 높아짐)
   - 이자 → 세금 → CFADS가 서로 물려 있어(순환참조) 수렴할 때까지 반복 계산
4) Equity IRR, Project IRR, DSCR, LLCR, LCOE, 투자회수기간
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from typing import Dict, List, Optional


@dataclass
class PFInputs:
    # ---- 프로젝트 ----
    project_name: str = "가상 해상풍력 500MW (예시)"
    capacity_mw: float = 500.0
    construction_start_year: int = 2027
    construction_years: int = 3
    capex_phasing: List[float] = field(default_factory=lambda: [0.2, 0.4, 0.4])
    operation_years: int = 25
    # ---- 발전 ----
    capacity_factor: float = 0.36          # 설비이용률
    availability: float = 0.96             # 가용률
    degradation: float = 0.002             # 연간 성능저하율
    # ---- 수익 ----
    contract_price: float = 175.0          # 원/kWh, 고정가격계약(SMP+REC 합산)
    contract_years: int = 20
    contract_escalation: float = 0.0
    merchant_price: float = 120.0          # 원/kWh, 계약 종료 후 시장가격(운영 1년차 기준)
    merchant_escalation: float = 0.01
    # ---- 비용 ----
    capex_per_mw: float = 42.0             # 억원/MW (개발비·건설이자 포함 가정)
    opex_per_mw: float = 1.1               # 억원/MW/년
    opex_escalation: float = 0.02
    insurance_rate: float = 0.004          # 연간 보험료율 (CAPEX 대비)
    # ---- 세무 ----
    tax_rate: float = 0.242                # 법인세율(지방세 포함 단순 가정)
    depreciation_years: int = 20           # 정액법
    # ---- 금융 ----
    interest_rate: float = 0.045           # 대출 All-in 금리
    debt_tenor: int = 18                   # 상환기간(운영 개시 후 년수)
    target_dscr: float = 1.30
    max_gearing: float = 0.75              # 최대 차입비율 (부채/CAPEX)
    # ---- 평가 ----
    discount_rate: float = 0.07            # LCOE 할인율
    cost_of_equity: float = 0.10           # Equity NPV 할인율

    @property
    def capex_total(self) -> float:
        return self.capacity_mw * self.capex_per_mw

    @property
    def periods(self) -> int:
        return self.construction_years + self.operation_years

    def validate(self) -> List[str]:
        errs = []
        if len(self.capex_phasing) != self.construction_years:
            errs.append("CAPEX 집행비율의 개수가 건설기간(년)과 같아야 합니다.")
        if abs(sum(self.capex_phasing) - 1.0) > 1e-6:
            errs.append("CAPEX 집행비율의 합계는 100%여야 합니다.")
        if self.debt_tenor > self.operation_years:
            errs.append("대출 상환기간은 운영기간보다 길 수 없습니다.")
        if self.target_dscr <= 0:
            errs.append("목표 DSCR은 0보다 커야 합니다.")
        if not 0 <= self.max_gearing < 1:
            errs.append("최대 차입비율은 0% 이상 100% 미만이어야 합니다.")
        return errs


@dataclass
class PFResult:
    inputs: PFInputs
    rows: Dict[str, List[float]]
    kpis: Dict[str, Optional[float]]
    sizing_constraint: str          # "DSCR" 또는 "Gearing"
    iterations: int


# --------------------------------------------------------------------------
# 금융 함수
# --------------------------------------------------------------------------
def npv(rate: float, cashflows: List[float]) -> float:
    """t=0 시점 현금흐름은 할인하지 않는 NPV (Excel: CF0 + NPV(r, CF1..))."""
    return sum(cf / (1 + rate) ** t for t, cf in enumerate(cashflows))


def irr(cashflows: List[float], lo: float = -0.99, hi: float = 1.0) -> Optional[float]:
    """이분법 IRR. 부호 변화가 없으면 None."""
    f_lo, f_hi = npv(lo, cashflows), npv(hi, cashflows)
    while f_lo * f_hi > 0 and hi < 100:
        hi *= 2
        f_hi = npv(hi, cashflows)
    if f_lo * f_hi > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        f_mid = npv(mid, cashflows)
        if abs(f_mid) < 1e-10:
            break
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def payback_years(cashflows: List[float]) -> Optional[float]:
    """누적 현금흐름이 0 이상이 되는 시점(선형보간, 첫 기간 시작 기준 년수)."""
    cum = 0.0
    for t, cf in enumerate(cashflows):
        prev = cum
        cum += cf
        if prev < 0 <= cum and cf != 0:
            return t + (-prev / cf)
    return None


# --------------------------------------------------------------------------
# 모델
# --------------------------------------------------------------------------
def run_model(inp: PFInputs, max_iter: int = 200, tol: float = 1e-9) -> PFResult:
    errs = inp.validate()
    if errs:
        raise ValueError(" / ".join(errs))

    C, N = inp.construction_years, inp.periods
    capex_total = inp.capex_total
    year = [inp.construction_start_year + t for t in range(N)]
    ops = [1 if t >= C else 0 for t in range(N)]
    opyr = [t - C + 1 if t >= C else 0 for t in range(N)]
    in_tenor = [1 if 1 <= opyr[t] <= inp.debt_tenor else 0 for t in range(N)]

    gen = [inp.capacity_mw * 8760 * inp.capacity_factor * inp.availability
           * (1 - inp.degradation) ** (opyr[t] - 1) * ops[t] for t in range(N)]  # MWh
    contract = [1 if 1 <= opyr[t] <= inp.contract_years else 0 for t in range(N)]
    price = []
    for t in range(N):
        if not ops[t]:
            price.append(0.0)
        elif contract[t]:
            price.append(inp.contract_price * (1 + inp.contract_escalation) ** (opyr[t] - 1))
        else:
            price.append(inp.merchant_price * (1 + inp.merchant_escalation) ** (opyr[t] - 1))
    revenue = [gen[t] * 1000 * price[t] / 1e8 for t in range(N)]
    esc = [(1 + inp.opex_escalation) ** (opyr[t] - 1) * ops[t] for t in range(N)]
    opex = [-inp.opex_per_mw * inp.capacity_mw * esc[t] for t in range(N)]
    insurance = [-capex_total * inp.insurance_rate * esc[t] for t in range(N)]
    ebitda = [revenue[t] + opex[t] + insurance[t] for t in range(N)]
    capex = [-capex_total * inp.capex_phasing[t] if t < C else 0.0 for t in range(N)]
    dep = [capex_total / inp.depreciation_years if 1 <= opyr[t] <= inp.depreciation_years else 0.0
           for t in range(N)]

    interest = [0.0] * N
    debt_prev, constraint, it = None, "DSCR", 0
    for it in range(1, max_iter + 1):
        # 세금(결손금 이월) → CFADS
        nol, ebt, taxable, tax, nol_open, nol_close = 0.0, [], [], [], [], []
        for t in range(N):
            e = ebitda[t] - dep[t] + interest[t]
            nol_open.append(nol)
            tx = max(0.0, e - nol)
            nol = max(0.0, nol - e)
            nol_close.append(nol)
            ebt.append(e); taxable.append(tx); tax.append(-tx * inp.tax_rate)
        cfads = [ebitda[t] + tax[t] for t in range(N)]

        # 목표 DSCR 기준 원리금 조각화 → 부채 규모
        ds_target = [max(0.0, cfads[t]) / inp.target_dscr * in_tenor[t] for t in range(N)]
        pv_ds = sum(ds_target[t] / (1 + inp.interest_rate) ** opyr[t] for t in range(N) if in_tenor[t])
        debt_cap = inp.max_gearing * capex_total
        if pv_ds <= debt_cap:
            debt, constraint = pv_ds, "DSCR"
        else:
            debt, constraint = debt_cap, "Gearing"
        scale = debt / pv_ds if pv_ds > 0 else 0.0
        ds = [d * scale for d in ds_target]

        # 상환 스케줄
        bal, new_interest, principal = debt, [0.0] * N, [0.0] * N
        opening, closing, draw = [0.0] * N, [0.0] * N, [0.0] * N
        running = 0.0
        for t in range(N):
            opening[t] = running
            if t < C:
                draw[t] = debt * inp.capex_phasing[t]
            elif in_tenor[t]:
                new_interest[t] = -opening[t] * inp.interest_rate
                principal[t] = -(ds[t] + new_interest[t])  # 원리금 − 이자 = 원금 (음수: 상환)
            running = opening[t] + draw[t] + principal[t]
            closing[t] = running
        # 부채 규모뿐 아니라 이자 스케줄 전체가 수렴해야 종료 (차입비율 제약 시에도 원리금 모양이 변함)
        converged = debt_prev is not None and abs(debt - debt_prev) < tol and \
            max(abs(a - b) for a, b in zip(new_interest, interest)) < tol
        interest, debt_prev = new_interest, debt
        if converged:
            break

    debt_service = [interest[t] + principal[t] for t in range(N)]
    dscr = [cfads[t] / -debt_service[t] if in_tenor[t] and debt_service[t] < 0 else None for t in range(N)]
    equity_cf = [capex[t] + draw[t] + cfads[t] + interest[t] + principal[t] for t in range(N)]
    project_cf = [capex[t] + ebitda[t] for t in range(N)]
    cum_equity = []
    s = 0.0
    for v in equity_cf:
        s += v
        cum_equity.append(s)

    dscr_vals = [d for d in dscr if d is not None]
    pv_cost = -npv(inp.discount_rate, capex) - npv(inp.discount_rate, [opex[t] + insurance[t] for t in range(N)])
    pv_kwh = npv(inp.discount_rate, [g * 1000 for g in gen])
    llcr_pv = sum(cfads[t] / (1 + inp.interest_rate) ** opyr[t] for t in range(N) if in_tenor[t])

    kpis = {
        "equity_irr": irr(equity_cf),
        "project_irr_pretax": irr(project_cf),
        "min_dscr": min(dscr_vals) if dscr_vals else None,
        "avg_dscr": sum(dscr_vals) / len(dscr_vals) if dscr_vals else None,
        "llcr": llcr_pv / debt if debt > 0 else None,
        "debt": debt,
        "equity": capex_total - debt,
        "capex_total": capex_total,
        "gearing": debt / capex_total if capex_total else None,
        "equity_npv": npv(inp.cost_of_equity, equity_cf),
        "lcoe": pv_cost * 1e8 / pv_kwh if pv_kwh else None,     # 원/kWh
        "payback_years": payback_years(equity_cf),               # 착공 시점 기준
        "annual_gen_gwh_y1": gen[C] / 1000 if N > C else None,
        "revenue_y1": revenue[C] if N > C else None,
        "ebitda_y1": ebitda[C] if N > C else None,
    }
    rows = dict(
        year=year, ops=ops, opyr=opyr, contract=contract, gen_mwh=gen, price=price,
        revenue=revenue, opex=opex, insurance=insurance, ebitda=ebitda, capex=capex,
        depreciation=dep, debt_open=opening, drawdown=draw, interest=interest,
        principal=principal, debt_close=closing, ebt=ebt, nol_open=nol_open,
        taxable=taxable, nol_close=nol_close, tax=tax, cfads=cfads,
        debt_service=debt_service, dscr=dscr, equity_cf=equity_cf,
        project_cf=project_cf, cum_equity_cf=cum_equity,
    )
    return PFResult(inputs=inp, rows=rows, kpis=kpis, sizing_constraint=constraint, iterations=it)


# --------------------------------------------------------------------------
# 민감도 분석
# --------------------------------------------------------------------------
SENSITIVITY_DRIVERS = [
    ("capex_per_mw", "CAPEX", "pct"),
    ("capacity_factor", "설비이용률", "pct"),
    ("contract_price", "고정계약 단가", "pct"),
    ("opex_per_mw", "OPEX", "pct"),
    ("interest_rate", "대출금리 (±100bp)", "bp"),
]


def sensitivity(inp: PFInputs, pct: float = 0.10, bp: float = 0.01) -> List[dict]:
    """주요 변수 ± 변동 시 Equity IRR·부채규모 변화 (부채는 매번 재산정)."""
    base = run_model(inp).kpis
    out = []
    for key, label, kind in SENSITIVITY_DRIVERS:
        v = getattr(inp, key)
        lo_v, hi_v = (v * (1 - pct), v * (1 + pct)) if kind == "pct" else (v - bp, v + bp)
        lo = run_model(replace(inp, **{key: lo_v})).kpis
        hi = run_model(replace(inp, **{key: hi_v})).kpis
        out.append({
            "driver": label, "key": key,
            "low_input": lo_v, "high_input": hi_v,
            "equity_irr_low": lo["equity_irr"], "equity_irr_high": hi["equity_irr"],
            "debt_low": lo["debt"], "debt_high": hi["debt"],
            "base_equity_irr": base["equity_irr"],
        })
    return out


def inputs_to_dict(inp: PFInputs) -> dict:
    return asdict(inp)
