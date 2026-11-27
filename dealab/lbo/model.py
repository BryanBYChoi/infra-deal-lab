"""LBO(차입매수) + 3-Statement + DCF 모델 — 계산 엔진.

연 단위, 금액 단위 억원. 0년차 = 인수 종결 시점(LTM), 1~H년차 = 보유기간 추정.

구조
1) Sources & Uses: 인수가(EV, cash-free debt-free) + 거래·금융 수수료 + 최소현금
   = 선순위 대출 + 후순위 대출 + 스폰서 출자
2) 3-Statement: 손익계산서 → 현금흐름표 → 재무상태표 (매년 대차 일치 검증)
3) 부채 스케줄: 선순위 의무상환 + 잉여현금 cash sweep, 후순위는 만기 일시상환(bullet)
   - 이자는 기초잔액 기준 → 순환참조 없음 (Excel도 같은 방식)
4) 회수(Exit): Exit EV = Exit 배수 × H년차 EBITDA, 지분가치 = EV − 순차입금
5) 수익률: IRR·MOIC, 가치창출 분해(EBITDA 성장 / 배수 변화 / 부채 상환 / 수수료)
6) DCF: 무차입 FCF, 영구성장(Gordon)과 Exit 배수 두 방식으로 기업가치 교차검증
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional

from dealab.pf.model import irr


@dataclass
class LBOInputs:
    company_name: str = "가상 제조기업 A (예시)"
    # ---- 영업 ----
    ltm_revenue: float = 1000.0               # 억원
    ltm_ebitda_margin: float = 0.15
    revenue_growth: List[float] = field(default_factory=lambda: [0.08, 0.07, 0.06, 0.05, 0.05])
    ebitda_margin: List[float] = field(default_factory=lambda: [0.155, 0.16, 0.165, 0.17, 0.17])
    da_pct_revenue: float = 0.03
    capex_pct_revenue: float = 0.035
    nwc_pct_revenue: float = 0.12             # 순운전자본 / 매출
    opening_ppe: float = 400.0                # 인수 시점 유형자산 장부가
    tax_rate: float = 0.242
    # ---- 거래 ----
    entry_multiple: float = 9.0               # EV / LTM EBITDA
    exit_multiple: float = 9.0
    transaction_fee_pct: float = 0.02         # EV 대비
    financing_fee_pct: float = 0.02           # 총 차입금 대비
    min_cash: float = 30.0
    # ---- 인수금융 ----
    senior_multiple: float = 3.5              # 선순위 / LTM EBITDA
    senior_rate: float = 0.060
    senior_amort: float = 0.05                # 연간 의무상환 (최초 원금 대비)
    cash_sweep: float = 0.75                  # 잉여현금 중 선순위 조기상환 비율
    sub_multiple: float = 1.0                 # 후순위 / LTM EBITDA
    sub_rate: float = 0.090
    # ---- DCF ----
    wacc: float = 0.10
    terminal_growth: float = 0.015

    @property
    def years(self) -> int:
        return len(self.revenue_growth)

    @property
    def ltm_ebitda(self) -> float:
        return self.ltm_revenue * self.ltm_ebitda_margin

    def validate(self) -> List[str]:
        errs = []
        if len(self.revenue_growth) != len(self.ebitda_margin):
            errs.append("매출성장률과 EBITDA 마진의 연도 수가 같아야 합니다.")
        if not 1 <= self.years <= 10:
            errs.append("보유기간은 1~10년이어야 합니다.")
        if self.wacc <= self.terminal_growth:
            errs.append("WACC는 영구성장률보다 커야 합니다.")
        if self.entry_multiple <= 0 or self.exit_multiple <= 0:
            errs.append("EV/EBITDA 배수는 0보다 커야 합니다.")
        if (self.senior_multiple + self.sub_multiple) * self.ltm_ebitda >= self.entry_ev + self.fees_and_cash:
            errs.append("차입금이 인수자금 총액 이상입니다. 차입 배수를 낮춰 주세요.")
        return errs

    @property
    def entry_ev(self) -> float:
        return self.entry_multiple * self.ltm_ebitda

    @property
    def fees_and_cash(self) -> float:
        debt = (self.senior_multiple + self.sub_multiple) * self.ltm_ebitda
        return self.entry_ev * self.transaction_fee_pct + debt * self.financing_fee_pct + self.min_cash


@dataclass
class LBOResult:
    inputs: LBOInputs
    sources_uses: Dict[str, float]
    rows: Dict[str, List[float]]          # 0..H
    returns: Dict[str, Optional[float]]
    bridge: Dict[str, float]
    dcf: Dict[str, float]
    warnings: List[str]


def run_lbo(inp: LBOInputs) -> LBOResult:
    errs = inp.validate()
    if errs:
        raise ValueError(" / ".join(errs))
    H = inp.years
    ebitda0 = inp.ltm_ebitda
    ev = inp.entry_ev
    senior0 = inp.senior_multiple * ebitda0
    sub0 = inp.sub_multiple * ebitda0
    debt0 = senior0 + sub0
    txn_fee = ev * inp.transaction_fee_pct
    fin_fee = debt0 * inp.financing_fee_pct
    uses_total = ev + txn_fee + fin_fee + inp.min_cash
    equity0 = uses_total - debt0
    nwc0 = inp.ltm_revenue * inp.nwc_pct_revenue
    goodwill = ev - nwc0 - inp.opening_ppe
    su = dict(senior=senior0, sub=sub0, sponsor_equity=equity0, sources_total=debt0 + equity0,
              purchase_ev=ev, transaction_fee=txn_fee, financing_fee=fin_fee, cash_to_bs=inp.min_cash,
              uses_total=uses_total)

    n = H + 1
    z = lambda: [0.0] * n  # noqa: E731
    R = {k: z() for k in [
        "revenue", "growth", "ebitda", "margin", "da", "ebit", "int_senior", "int_sub", "interest",
        "ebt", "tax", "net_income", "nwc", "d_nwc", "capex", "cfo", "cfi", "fcf_pre_debt",
        "mandatory", "cash_avail_sweep", "sweep", "cash", "senior", "sub", "total_debt", "ppe",
        "goodwill", "total_assets", "equity", "total_le", "balance_check", "net_debt",
        "lev_total", "lev_senior", "int_cover", "ufcf",
    ]}
    R["year"] = list(range(n))
    R["revenue"][0], R["ebitda"][0], R["margin"][0] = inp.ltm_revenue, ebitda0, inp.ltm_ebitda_margin
    R["nwc"][0], R["ppe"][0], R["goodwill"][0] = nwc0, inp.opening_ppe, goodwill
    R["cash"][0], R["senior"][0], R["sub"][0] = inp.min_cash, senior0, sub0
    R["equity"][0] = equity0 - txn_fee - fin_fee      # 수수료는 비용처리(자본 감소)
    warnings: List[str] = []

    for t in range(1, n):
        g, m = inp.revenue_growth[t - 1], inp.ebitda_margin[t - 1]
        rev = R["revenue"][t - 1] * (1 + g)
        ebitda = rev * m
        da = rev * inp.da_pct_revenue
        ebit = ebitda - da
        i_sen = R["senior"][t - 1] * inp.senior_rate
        i_sub = R["sub"][t - 1] * inp.sub_rate
        ebt = ebit - i_sen - i_sub
        tax = max(0.0, ebt) * inp.tax_rate
        ni = ebt - tax
        nwc = rev * inp.nwc_pct_revenue
        d_nwc = nwc - R["nwc"][t - 1]
        capex = rev * inp.capex_pct_revenue
        cfo = ni + da - d_nwc
        cfi = -capex
        fcf = cfo + cfi
        mand = min(R["senior"][t - 1], senior0 * inp.senior_amort)
        avail = R["cash"][t - 1] + fcf - mand - inp.min_cash
        sweep = max(0.0, min(avail * inp.cash_sweep, R["senior"][t - 1] - mand))
        cash = R["cash"][t - 1] + fcf - mand - sweep
        senior = R["senior"][t - 1] - mand - sweep
        sub = R["sub"][t - 1]
        ppe = R["ppe"][t - 1] + capex - da
        equity = R["equity"][t - 1] + ni
        for k, v in dict(revenue=rev, growth=g, ebitda=ebitda, margin=m, da=da, ebit=ebit,
                         int_senior=i_sen, int_sub=i_sub, interest=i_sen + i_sub, ebt=ebt, tax=tax,
                         net_income=ni, nwc=nwc, d_nwc=d_nwc, capex=capex, cfo=cfo, cfi=cfi,
                         fcf_pre_debt=fcf, mandatory=mand, cash_avail_sweep=avail, sweep=sweep,
                         cash=cash, senior=senior, sub=sub, ppe=ppe, goodwill=goodwill,
                         equity=equity).items():
            R[k][t] = v
        R["ufcf"][t] = ebit * (1 - inp.tax_rate) + da - capex - d_nwc
        if cash < 0:
            warnings.append(f"{t}년차 현금이 음수입니다(리볼버 필요). 의무상환·차입 규모를 확인하세요.")

    for t in range(n):
        R["total_debt"][t] = R["senior"][t] + R["sub"][t]
        R["total_assets"][t] = R["cash"][t] + R["nwc"][t] + R["ppe"][t] + R["goodwill"][t]
        R["total_le"][t] = R["total_debt"][t] + R["equity"][t]
        R["balance_check"][t] = R["total_assets"][t] - R["total_le"][t]
        R["net_debt"][t] = R["total_debt"][t] - R["cash"][t]
        e = R["ebitda"][t]
        R["lev_total"][t] = R["total_debt"][t] / e if e else 0.0
        R["lev_senior"][t] = R["senior"][t] / e if e else 0.0
        R["int_cover"][t] = e / R["interest"][t] if R["interest"][t] else 0.0

    # ---- Exit & 수익률 ----
    exit_ev = inp.exit_multiple * R["ebitda"][H]
    exit_equity = exit_ev - R["net_debt"][H]
    flows = [-equity0] + [0.0] * (H - 1) + [exit_equity]
    ret = dict(
        irr=irr(flows), moic=exit_equity / equity0 if equity0 else None,
        exit_ev=exit_ev, exit_net_debt=R["net_debt"][H], exit_equity=exit_equity,
        equity_in=equity0, holding_years=H,
        entry_leverage=debt0 / ebitda0, exit_leverage=R["total_debt"][H] / R["ebitda"][H],
        min_int_cover=min(R["int_cover"][1:]), max_balance_diff=max(abs(x) for x in R["balance_check"]),
    )
    R["equity_flow"] = flows
    net_debt0 = debt0 - inp.min_cash
    bridge = {
        "EBITDA 성장": inp.entry_multiple * (R["ebitda"][H] - ebitda0),
        "배수 변화": (inp.exit_multiple - inp.entry_multiple) * R["ebitda"][H],
        "순차입금 감소": net_debt0 - R["net_debt"][H],
        "거래·금융 수수료": -(txn_fee + fin_fee),
    }
    bridge["합계 (= 지분가치 증가)"] = sum(bridge.values())

    # ---- DCF (0년차 기준, 연말 할인) ----
    w, gT = inp.wacc, inp.terminal_growth
    pv_fcf = sum(R["ufcf"][t] / (1 + w) ** t for t in range(1, n))
    tv_g = R["ufcf"][H] * (1 + gT) / (w - gT)
    tv_x = inp.exit_multiple * R["ebitda"][H]
    ev_g = pv_fcf + tv_g / (1 + w) ** H
    ev_x = pv_fcf + tv_x / (1 + w) ** H
    dcf = dict(pv_fcf=pv_fcf, tv_gordon=tv_g, tv_exit=tv_x, ev_gordon=ev_g, ev_exit=ev_x,
               implied_multiple_gordon=ev_g / ebitda0, implied_multiple_exit=ev_x / ebitda0,
               premium_vs_gordon=ev / ev_g - 1, tv_share_gordon=(tv_g / (1 + w) ** H) / ev_g)

    if ret["entry_leverage"] > 6:
        warnings.append("인수 시 총차입/EBITDA가 6배를 넘습니다(고레버리지).")
    if ret["min_int_cover"] < 2:
        warnings.append("이자보상배율(EBITDA/이자)이 2배 미만인 해가 있습니다.")
    return LBOResult(inp, su, R, ret, bridge, dcf, warnings)


def irr_grid(inp: LBOInputs, entry: List[float], exit_: List[float]) -> List[List[Optional[float]]]:
    """Entry 배수 × Exit 배수 IRR 표 (행: entry, 열: exit)."""
    out = []
    for e in entry:
        row = []
        for x in exit_:
            try:
                row.append(run_lbo(replace(inp, entry_multiple=e, exit_multiple=x)).returns["irr"])
            except ValueError:
                row.append(None)
        out.append(row)
    return out


def dcf_grid(inp: LBOInputs, waccs: List[float], growths: List[float]) -> List[List[Optional[float]]]:
    """WACC × 영구성장률 DCF 기업가치 표 (Gordon)."""
    out = []
    for w in waccs:
        row = []
        for g in growths:
            if w <= g:
                row.append(None)
                continue
            row.append(run_lbo(replace(inp, wacc=w, terminal_growth=g)).dcf["ev_gordon"])
        out.append(row)
    return out
