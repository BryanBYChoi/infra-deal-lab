"""노트와 재무모델을 잇는 시나리오 계산.

bid_price: 해상풍력 고정가격계약 입찰가(상한가 대비 할인율)와 CAPEX를 바꿨을 때
           가상 프로젝트의 Equity IRR·부채규모·DSCR이 어떻게 달라지는지 계산합니다.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional, Sequence

from dealab.pf.model import PFInputs, run_model

# 2026년 하반기 해상풍력 고정가격계약 경쟁입찰 상한가격 (SMP+1REC, 원/kWh, 육지 기준)
CAP_FIXED_2026H2 = 168.937
CAP_FLOATING_2026H2 = 174.003

DEFAULT_DISCOUNTS = (0.0, 0.025, 0.05, 0.075, 0.10)


def bid_price_scenarios(cap_price: float = CAP_FIXED_2026H2,
                        discounts: Sequence[float] = DEFAULT_DISCOUNTS,
                        capex_per_mw: Optional[float] = None,
                        base: Optional[PFInputs] = None) -> List[Dict]:
    """할인율별 결과. 부채는 시나리오마다 목표 DSCR 기준으로 다시 산정합니다."""
    base = base or PFInputs()
    if capex_per_mw is not None:
        base = replace(base, capex_per_mw=capex_per_mw)
    rows = []
    for d in discounts:
        price = cap_price * (1 - d)
        k = run_model(replace(base, contract_price=price)).kpis
        rows.append({
            "discount": d, "bid_price": price,
            "equity_irr": k["equity_irr"], "project_irr": k["project_irr_pretax"],
            "debt": k["debt"], "gearing": k["gearing"], "min_dscr": k["min_dscr"],
            "lcoe": k["lcoe"],
        })
    return rows


def breakeven_discount(target_irr: float, cap_price: float = CAP_FIXED_2026H2,
                       capex_per_mw: Optional[float] = None, base: Optional[PFInputs] = None,
                       lo: float = -0.30, hi: float = 0.50) -> Optional[float]:
    """Equity IRR이 목표치가 되는 최대 할인율(이분법). 범위 안에서 못 찾으면 None."""
    def irr_at(d: float) -> float:
        r = bid_price_scenarios(cap_price, [d], capex_per_mw, base)[0]["equity_irr"]
        return -1.0 if r is None else r

    f_lo, f_hi = irr_at(lo) - target_irr, irr_at(hi) - target_irr
    if f_lo < 0 or f_hi > 0:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if irr_at(mid) - target_irr > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def scenario_markdown(rows: List[Dict], cap_price: float, capex_per_mw: float) -> str:
    """발행용 마크다운 표."""
    head = (f"### 모델 연결: 입찰가 할인율별 가상 500MW 고정식 프로젝트 (상한가 {cap_price:.3f}원/kWh, "
            f"CAPEX {capex_per_mw:.1f}억원/MW)\n\n"
            "| 상한가 대비 할인 | 입찰가 (원/kWh) | Equity IRR | Project IRR(세전) | 부채 (억원) | 최소 DSCR |\n"
            "|---|---|---|---|---|---|")
    lines = [head]
    for r in rows:
        eq = "n/a" if r["equity_irr"] is None else f"{r['equity_irr']:.1%}"
        pj = "n/a" if r["project_irr"] is None else f"{r['project_irr']:.1%}"
        lines.append(f"| {r['discount']:.1%} | {r['bid_price']:.1f} | {eq} | {pj} | "
                     f"{r['debt']:,.0f} | {r['min_dscr']:.2f}x |")
    lines.append("\n*가정: 설비이용률 36%, 계약 20년, 금리 4.5%, 목표 DSCR 1.30x, 최대 차입비율 75% 등 "
                 "PF 모델 기본값(가상). 실제 사업과 무관합니다.*")
    return "\n".join(lines)
