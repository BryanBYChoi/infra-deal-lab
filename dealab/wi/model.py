"""진술보장보험(W&I) 계산기 — 손실 배분과 몬테카를로 시뮬레이션.

세 가지 구조를 같은 손실 시나리오로 비교합니다 (금액 단위: 억원).
  A. 보험 없음      : 매도인이 SPA 한도(Cap)·바스켓 범위에서 배상, 나머지는 매수인
  B. W&I + 분담     : 자기부담금(retention) 구간을 매도인이 일부 부담, 그 위는 보험사(한도까지)
  C. W&I + Clean exit: 매도인 책임 0, 자기부담금은 매수인, 그 위는 보험사(한도까지)

공통 가정
- 건당 최소청구금액(de minimis) 미만 청구는 누구에게도 청구 불가 → 매수인 부담
- 'W&I 면책 유형' 손실(인지 사항·환경·제조물책임 등)은 보험·일반 진술보장으로 회수되지 않고,
  특별손해배상(specific indemnity)이 있으면 그 한도까지 매도인이 부담
- 보험료는 보상한도 × 보험료율, 매도인 분담 비율만큼 매도인 부담
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import numpy as np

STRUCTURES = {
    "A": "A. 보험 없음 (SPA 매도인 책임)",
    "B": "B. W&I + 자기부담금 매도인 분담",
    "C": "C. W&I + Clean exit (매도인 책임 0)",
}


@dataclass
class WIInputs:
    deal_value: float = 1350.0               # 매매대금(억원)
    # ---- SPA 매도인 책임 (구조 A) ----
    seller_cap_pct: float = 0.05             # 매매대금 대비
    basket_pct: float = 0.01                 # 매매대금 대비
    basket_deductible: bool = True           # True=공제형(초과분만), False=전액형(tipping)
    de_minimis: float = 1.0                  # 건당 최소청구금액(억원)
    # ---- W&I 보험 (구조 B·C) ----
    wi_limit_pct: float = 0.10               # 보상한도 / 매매대금
    retention_pct: float = 0.005             # 자기부담금 / 매매대금
    premium_rate: float = 0.025              # 보험료 / 보상한도
    seller_premium_share: float = 0.0        # 매도인 보험료 분담 비율
    seller_retention_share: float = 0.5      # 구조 B: 자기부담금 중 매도인 부담 비율
    # ---- 특별손해배상 (면책 유형 손실) ----
    specific_indemnity: bool = False
    si_cap_pct: float = 0.05
    # ---- 손실 시나리오 ----
    claim_frequency: float = 0.2             # 보험기간 중 기대 청구 건수 (포아송 λ)
    severity_median_pct: float = 0.005       # 건당 손실 중앙값 / 매매대금 (로그정규)
    severity_sigma: float = 1.4              # 로그정규 σ (꼬리 두께)
    excluded_share: float = 0.25             # 청구 중 W&I 면책 유형 비율
    simulations: int = 20000
    seed: int = 7

    def validate(self) -> List[str]:
        e = []
        if self.deal_value <= 0:
            e.append("매매대금은 0보다 커야 합니다.")
        for k in ("seller_cap_pct", "basket_pct", "wi_limit_pct", "retention_pct", "premium_rate",
                  "seller_premium_share", "seller_retention_share", "si_cap_pct", "excluded_share"):
            if not 0 <= getattr(self, k) <= 1:
                e.append(f"{k}는 0~100% 범위여야 합니다.")
        if self.claim_frequency < 0 or self.severity_sigma <= 0 or self.severity_median_pct <= 0:
            e.append("손실 시나리오 모수가 올바르지 않습니다.")
        if not 1000 <= self.simulations <= 200000:
            e.append("시뮬레이션 횟수는 1,000~200,000회입니다.")
        return e

    # 금액 환산
    @property
    def cap(self): return self.seller_cap_pct * self.deal_value
    @property
    def basket(self): return self.basket_pct * self.deal_value
    @property
    def limit(self): return self.wi_limit_pct * self.deal_value
    @property
    def retention(self): return self.retention_pct * self.deal_value
    @property
    def premium(self): return self.limit * self.premium_rate
    @property
    def si_cap(self): return self.si_cap_pct * self.deal_value


def allocate(covered, excluded, inp: WIInputs, structure: str) -> Dict[str, np.ndarray]:
    """de minimis 적용 후 '청구 가능' 손실(covered: W&I 보장 유형, excluded: 면책 유형)을 배분.

    numpy 배열·스칼라 모두 가능. 반환: seller / insurer / buyer (모두 손실 부담액, 보험료 제외).
    """
    cov = np.asarray(covered, dtype=float)
    exc = np.asarray(excluded, dtype=float)
    si = np.minimum(exc, inp.si_cap) if inp.specific_indemnity else np.zeros_like(exc)
    if structure == "A":
        if inp.basket_deductible:
            seller_rw = np.minimum(inp.cap, np.maximum(0.0, cov - inp.basket))
        else:
            seller_rw = np.where(cov > inp.basket, np.minimum(inp.cap, cov), 0.0)
        insurer = np.zeros_like(cov)
    elif structure in ("B", "C"):
        insurer = np.minimum(inp.limit, np.maximum(0.0, cov - inp.retention))
        share = inp.seller_retention_share if structure == "B" else 0.0
        seller_rw = np.minimum(cov, inp.retention) * share
    else:
        raise ValueError(structure)
    seller = seller_rw + si
    buyer = cov + exc - seller - insurer
    return {"seller": seller, "insurer": insurer, "buyer": buyer}


def simulate_losses(inp: WIInputs):
    """포아송 건수 × 로그정규 손실. 반환: (청구가능 보장유형 합, 청구가능 면책유형 합, 소액 미청구 합, 총손실)."""
    rng = np.random.default_rng(inp.seed)
    n = rng.poisson(inp.claim_frequency, inp.simulations)
    total_claims = int(n.sum())
    mu = np.log(inp.severity_median_pct * inp.deal_value)
    sev = rng.lognormal(mu, inp.severity_sigma, total_claims)
    is_exc = rng.random(total_claims) < inp.excluded_share
    small = sev < inp.de_minimis
    idx = np.repeat(np.arange(inp.simulations), n)
    cov = np.bincount(idx, weights=sev * (~is_exc) * (~small), minlength=inp.simulations)
    exc = np.bincount(idx, weights=sev * is_exc * (~small), minlength=inp.simulations)
    sml = np.bincount(idx, weights=sev * small, minlength=inp.simulations)
    return cov, exc, sml, cov + exc + sml


def _stats(x: np.ndarray, dv: float) -> Dict[str, float]:
    return {"mean": float(x.mean()), "p95": float(np.quantile(x, 0.95)), "p99": float(np.quantile(x, 0.99)),
            "prob_over_1pct": float((x > 0.01 * dv).mean()), "max": float(x.max())}


def run_wi(inp: WIInputs) -> Dict:
    errs = inp.validate()
    if errs:
        raise ValueError(" / ".join(errs))
    cov, exc, sml, total = simulate_losses(inp)
    out = {"loss": _stats(total, inp.deal_value), "prob_any_claim": float((total > 0).mean()),
           "structures": {}, "samples": {}}
    for s in STRUCTURES:
        a = allocate(cov, exc, inp, s)
        buyer_loss = a["buyer"] + sml
        prem = inp.premium if s != "A" else 0.0
        buyer_prem = prem * (1 - inp.seller_premium_share)
        seller_prem = prem * inp.seller_premium_share
        out["structures"][s] = {
            "label": STRUCTURES[s],
            "premium_total": prem, "premium_buyer": buyer_prem, "premium_seller": seller_prem,
            "buyer_loss": _stats(buyer_loss, inp.deal_value),
            "seller_pay": _stats(a["seller"], inp.deal_value),
            "insurer_pay": _stats(a["insurer"], inp.deal_value),
            "buyer_total_cost_mean": float(buyer_loss.mean() + buyer_prem),
            "seller_total_cost_mean": float(a["seller"].mean() + seller_prem),
            "insurer_loss_ratio": float(a["insurer"].mean() / prem) if prem else None,
        }
        out["samples"][s] = buyer_loss
    A, C = out["structures"]["A"], out["structures"]["C"]
    # 매도인이 Clean exit로 덜어내는 기대 부담 → 매수인이 가격 조정으로 요구할 근거
    out["clean_exit_value_to_seller"] = A["seller_total_cost_mean"] - C["seller_total_cost_mean"]
    out["fair_price_concession_C"] = C["buyer_total_cost_mean"] - A["buyer_total_cost_mean"]
    return out


LOSS_GRID_PCT = [0.001, 0.005, 0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.30]


def allocation_table(inp: WIInputs, grid_pct: List[float] = LOSS_GRID_PCT) -> List[Dict]:
    """단일 청구(보장 유형) 손실 규모별 부담 주체 — Excel 수식 표와 동일한 로직."""
    rows = []
    for p in grid_pct:
        loss = p * inp.deal_value
        claimable = loss if loss >= inp.de_minimis else 0.0
        row = {"loss_pct": p, "loss": loss}
        for s in STRUCTURES:
            a = allocate(claimable, 0.0, inp, s)
            row[s] = {k: float(v) + (0.0 if k != "buyer" else loss - claimable) for k, v in a.items()}
        rows.append(row)
    return rows
