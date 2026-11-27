import re
import sys
from dataclasses import asdict
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.contract.rules import review as rule_review  # noqa: E402
from dealab.wi import STRUCTURES, WIInputs, allocation_table, run_wi  # noqa: E402
from dealab.wi.excel import to_excel_bytes  # noqa: E402

BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#8a8a8a"
D = WIInputs()
SAMPLE = (ROOT / "dealab" / "contract" / "samples" / "sample_spa_ko.txt").read_text(encoding="utf-8")

st.title("🛡️ 진술보장보험(W&I) 계산기")
st.caption("같은 손실 시나리오에서 ‘보험 없음 / W&I + 자기부담금 분담 / W&I + Clean exit’ 세 구조의 "
           "매수인·매도인·보험사 부담을 몬테카를로로 비교합니다 · 단위: 억원 · 교육용 예시")

DEFAULTS = {
    "deal_value": D.deal_value, "cap": D.seller_cap_pct * 100, "basket": D.basket_pct * 100,
    "deductible": D.basket_deductible, "dmin": D.de_minimis,
}
for k, v in DEFAULTS.items():
    st.session_state.setdefault(f"wi_{k}", v)


def load_from_sample():
    """계약 검토 모듈의 규칙 엔진으로 샘플 SPA에서 조건을 뽑아 채웁니다."""
    c = {x["category"]: x for x in rule_review(SAMPLE)["clauses"]}
    price = re.search(r"₩([\d,]+)", SAMPLE)
    if price:
        st.session_state["wi_deal_value"] = float(price.group(1).replace(",", "")) / 1e8
    if c["cap"]["extracted"].get("cap_pct") is not None:
        st.session_state["wi_cap"] = float(c["cap"]["extracted"]["cap_pct"])
    if c["basket"]["extracted"].get("basket_pct") is not None:
        st.session_state["wi_basket"] = float(c["basket"]["extracted"]["basket_pct"])
    st.session_state["wi_deductible"] = "공제형" in c["basket"]["summary"]
    m = re.search(r"(\d+)억원", c["basket"]["extracted"].get("de_minimis") or "")
    if m:
        st.session_state["wi_dmin"] = float(m.group(1))
    st.session_state["wi_loaded"] = True


with st.sidebar:
    st.header("가정")
    st.button("⚖️ 계약 검토 샘플 SPA 조건 불러오기", on_click=load_from_sample,
              help="투자계약 검토 모듈의 규칙 엔진으로 가상 SPA에서 매매대금·한도·바스켓·최소청구금액을 추출합니다.")
    if st.session_state.get("wi_loaded"):
        st.caption("✓ 샘플 SPA 제2조·제9조에서 추출한 조건을 반영했습니다.")
    with st.expander("SPA 매도인 책임 (구조 A)", expanded=True):
        deal = st.number_input("매매대금 (억원)", 1.0, 1e6, step=50.0, key="wi_deal_value")
        cap = st.number_input("매도인 배상한도 (매매대금 대비 %)", 0.0, 100.0, step=1.0, key="wi_cap") / 100
        basket = st.number_input("바스켓 (매매대금 대비 %)", 0.0, 20.0, step=0.25, key="wi_basket") / 100
        deductible = st.toggle("공제형 바스켓 (초과분만 배상)", key="wi_deductible",
                               help="끄면 전액형(tipping): 바스켓을 넘으면 처음부터 전액 배상")
        dmin = st.number_input("건당 최소청구금액 (억원)", 0.0, 1e4, step=0.5, key="wi_dmin")
    with st.expander("W&I 보험 (구조 B·C)", expanded=True):
        limit = st.number_input("보상한도 (매매대금 대비 %)", 0.0, 100.0, D.wi_limit_pct * 100, 1.0) / 100
        ret = st.number_input("자기부담금 (매매대금 대비 %)", 0.0, 10.0, D.retention_pct * 100, 0.1) / 100
        prate = st.number_input("보험료율 (보상한도 대비 %)", 0.0, 20.0, D.premium_rate * 100, 0.1,
                                help="국내 실무에서 보상한도의 대략 1.5%~3%대 후반으로 알려져 있습니다(방법론 탭 출처).") / 100
        pshare = st.slider("매도인 보험료 분담 (%)", 0, 100, int(D.seller_premium_share * 100)) / 100
        rshare = st.slider("구조 B: 자기부담금 중 매도인 분담 (%)", 0, 100, int(D.seller_retention_share * 100)) / 100
    with st.expander("W&I 면책 유형 · 특별손해배상"):
        exc = st.slider("청구 중 W&I 면책 유형 비율 (%)", 0, 100, int(D.excluded_share * 100),
                        help="인지 사항·환경·제조물책임 등 보험이 보장하지 않는 유형") / 100
        si = st.toggle("면책 유형 손실에 특별손해배상 적용", D.specific_indemnity)
        si_cap = st.number_input("특별손해배상 한도 (매매대금 대비 %)", 0.0, 100.0, D.si_cap_pct * 100, 1.0) / 100
    with st.expander("손실 시나리오"):
        lam = st.number_input("보험기간 중 기대 청구 건수 (λ)", 0.0, 5.0, D.claim_frequency, 0.05)
        med = st.number_input("건당 손실 중앙값 (매매대금 대비 %)", 0.01, 50.0, D.severity_median_pct * 100, 0.1) / 100
        sig = st.number_input("손실 분포 꼬리 두께 (로그정규 σ)", 0.1, 3.0, D.severity_sigma, 0.1)
        nsim = st.select_slider("시뮬레이션 횟수", [5000, 10000, 20000, 50000, 100000], D.simulations)
        seed = st.number_input("난수 시드", 0, 10**6, D.seed, 1)

inp = WIInputs(deal_value=deal, seller_cap_pct=cap, basket_pct=basket, basket_deductible=deductible,
               de_minimis=dmin, wi_limit_pct=limit, retention_pct=ret, premium_rate=prate,
               seller_premium_share=pshare, seller_retention_share=rshare, specific_indemnity=si,
               si_cap_pct=si_cap, claim_frequency=lam, severity_median_pct=med, severity_sigma=sig,
               simulations=int(nsim), seed=int(seed))
errs = inp.validate()
if errs:
    for e in errs:
        st.error(e)
    st.stop()


@st.cache_data(show_spinner=False)
def compute(params):
    p = WIInputs(**params)
    r = run_wi(p)
    xlsx = to_excel_bytes(p, r)
    return r, allocation_table(p), xlsx


res, table, xlsx = compute(asdict(inp))
S = res["structures"]

c = st.columns(3)
for col, s in zip(c, STRUCTURES):
    v = S[s]
    col.markdown(f"**{STRUCTURES[s]}**")
    col.metric("매수인 기대 총비용", f"{v['buyer_total_cost_mean']:,.2f} 억원",
               help="매수인 부담 보험료 + 기대 손실 부담")
    col.metric("매수인 손실 99% VaR", f"{v['buyer_loss']['p99']:,.1f} 억원",
               help="100번 중 1번 꼴로 이보다 큰 손실을 매수인이 떠안음")
    col.metric("매도인 기대 부담", f"{v['seller_total_cost_mean']:,.2f} 억원")

st.info(
    f"보험기간 중 청구가 1건 이상 생길 확률 {res['prob_any_claim']:.0%}, 기대 총손실 {res['loss']['mean']:,.1f}억원. "
    f"W&I 보험료 {S['C']['premium_total']:,.2f}억원 대비 보험사 기대 손해율 {S['C']['insurer_loss_ratio']:.0%}. "
    f"Clean exit(C)로 매도인은 기대 부담 **{res['clean_exit_value_to_seller']:,.2f}억원**을 덜고, 매수인 기대 비용은 "
    f"**{res['fair_price_concession_C']:,.2f}억원** 늘어납니다 → 가격 조정 협상의 출발점."
)
st.download_button("📥 Excel (부담 주체 표는 수식)", xlsx, "wi_calculator.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")

t1, t2, t3, t4 = st.tabs(["기대 비용 vs 꼬리 위험", "손실 규모별 부담 주체", "상세 지표", "방법론"])
short = {"A": "A. 보험 없음", "B": "B. W&I+분담", "C": "C. Clean exit"}

with t1:
    a, b = st.columns(2)
    with a:
        st.markdown("**매수인 기대 총비용 (억원)**")
        cost = pd.DataFrame([{"구조": short[s], "항목": "보험료", "억원": S[s]["premium_buyer"]} for s in STRUCTURES] +
                            [{"구조": short[s], "항목": "기대 손실 부담", "억원": S[s]["buyer_loss"]["mean"]} for s in STRUCTURES])
        st.altair_chart(alt.Chart(cost).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3, stroke="white", strokeWidth=2).encode(
            x=alt.X("구조:N", sort=list(short.values()), title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("억원:Q", stack=True),
            color=alt.Color("항목:N", scale=alt.Scale(domain=["기대 손실 부담", "보험료"], range=[BLUE, ORANGE]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["구조", "항목", alt.Tooltip("억원:Q", format=",.2f")]).properties(height=300), width="stretch")
    with b:
        st.markdown("**매수인 손실 초과확률 P(손실 > x)**")
        xmax = max(float(np.quantile(res["samples"]["A"], 0.995)), 1.0)
        xs = np.linspace(0, xmax, 60)
        ex = pd.DataFrame([{"x (억원)": float(x), "구조": short[s], "초과확률": float((res["samples"][s] > x).mean())}
                           for s in STRUCTURES for x in xs])
        st.altair_chart(alt.Chart(ex).mark_line(strokeWidth=2).encode(
            x=alt.X("x (억원):Q"), y=alt.Y("초과확률:Q", axis=alt.Axis(format="%")),
            color=alt.Color("구조:N", scale=alt.Scale(domain=list(short.values()), range=[GRAY, BLUE, AQUA]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["구조", alt.Tooltip("x (억원):Q", format=",.1f"), alt.Tooltip("초과확률:Q", format=".2%")]
        ).properties(height=300), width="stretch")
    st.caption("W&I는 평균 비용을 낮추는 상품이 아니라 큰 손실(꼬리 위험)을 보험사로 넘기는 상품입니다. "
               "왼쪽(평균)과 오른쪽(꼬리)을 함께 보세요.")

with t2:
    pick = st.radio("구조", list(STRUCTURES), format_func=lambda s: STRUCTURES[s], horizontal=True, index=2)
    rows = []
    for r in table:
        lab = f"{r['loss_pct']:.1%}"
        for who, name in (("seller", "매도인"), ("insurer", "보험사"), ("buyer", "매수인")):
            rows.append({"손실 (매매대금 대비)": lab, "부담 주체": name, "억원": r[pick][who], "손실액": r["loss"]})
    al = pd.DataFrame(rows)
    st.altair_chart(alt.Chart(al).mark_bar(stroke="white", strokeWidth=2).encode(
        x=alt.X("손실 (매매대금 대비):N", sort=[f"{r['loss_pct']:.1%}" for r in table], axis=alt.Axis(labelAngle=0)),
        y=alt.Y("억원:Q", stack=True),
        color=alt.Color("부담 주체:N", scale=alt.Scale(domain=["매도인", "보험사", "매수인"], range=[GRAY, AQUA, BLUE]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["손실 (매매대금 대비)", "부담 주체", alt.Tooltip("억원:Q", format=",.2f"), alt.Tooltip("손실액:Q", format=",.1f")]
    ).properties(height=320), width="stretch")
    tbl = pd.DataFrame([{"손실/매매대금": f"{r['loss_pct']:.1%}", "손실액": r["loss"],
                         "A 매도인": r["A"]["seller"], "A 매수인": r["A"]["buyer"],
                         "B 매도인": r["B"]["seller"], "B 보험사": r["B"]["insurer"], "B 매수인": r["B"]["buyer"],
                         "C 보험사": r["C"]["insurer"], "C 매수인": r["C"]["buyer"]} for r in table])
    st.dataframe(tbl.style.format({c: "{:,.2f}" for c in tbl.columns if c != "손실/매매대금"}),
                 hide_index=True, width="stretch")
    st.caption("단일 청구(W&I 보장 유형) 기준. Excel 파일의 Allocation 시트에 같은 표가 수식으로 들어 있습니다.")

with t3:
    def row(label, fn, fmt):
        return {"지표": label, **{short[s]: fmt(fn(S[s])) for s in STRUCTURES}}
    f2 = lambda v: "–" if v is None else f"{v:,.2f}"      # noqa: E731
    fp = lambda v: "–" if v is None else f"{v:.1%}"       # noqa: E731
    st.dataframe(pd.DataFrame([
        row("보험료 총액", lambda s: s["premium_total"], f2),
        row("보험료 — 매수인", lambda s: s["premium_buyer"], f2),
        row("매수인 기대 손실", lambda s: s["buyer_loss"]["mean"], f2),
        row("매수인 손실 95% VaR", lambda s: s["buyer_loss"]["p95"], f2),
        row("매수인 손실 99% VaR", lambda s: s["buyer_loss"]["p99"], f2),
        row("매수인 손실 > 매매대금 1% 확률", lambda s: s["buyer_loss"]["prob_over_1pct"], fp),
        row("매도인 기대 지급", lambda s: s["seller_pay"]["mean"], f2),
        row("보험사 기대 지급", lambda s: s["insurer_pay"]["mean"], f2),
        row("보험사 기대 손해율", lambda s: s["insurer_loss_ratio"], fp),
    ]), hide_index=True, width="stretch")

with t4:
    st.markdown((ROOT / "docs" / "WI_GUIDE.md").read_text(encoding="utf-8"))

st.divider()
st.caption("교육·참고용 모델이며 보험·법률 자문이 아닙니다. 실제 보험료·약관은 보험중개사·보험사 견적으로 확인하세요. · "
           "[GitHub 소스](https://github.com/BryanBYChoi/infra-deal-lab)")
