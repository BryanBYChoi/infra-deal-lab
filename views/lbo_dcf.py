import sys
from dataclasses import asdict
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dealab.lbo import LBOInputs, dcf_grid, irr_grid, run_lbo  # noqa: E402
from dealab.lbo.excel import to_excel_bytes  # noqa: E402
from dealab.lbo.memo import to_docx_bytes  # noqa: E402

BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#8a8a8a"
D = LBOInputs()

st.title("🏭 LBO · 3-Statement · DCF")
st.caption("인수금융 구조 → 3-Statement 추정 → 회수 수익률(IRR·MOIC) → DCF 교차검증 → 투자심의 요약 자동 생성 · 단위: 억원 · 가상 예시")


def pct(label, value, step=0.5, help=None):
    return st.number_input(f"{label} (%)", value=round(value * 100, 4), step=step, format="%.2f", help=help) / 100


with st.sidebar:
    st.header("가정")
    with st.expander("대상 기업", expanded=True):
        name = st.text_input("회사명", D.company_name)
        rev = st.number_input("LTM 매출 (억원)", 1.0, 1e6, D.ltm_revenue, 50.0)
        margin0 = pct("LTM EBITDA 마진", D.ltm_ebitda_margin)
        da = pct("감가상각비 / 매출", D.da_pct_revenue, 0.1)
        capex = pct("CAPEX / 매출", D.capex_pct_revenue, 0.1)
        nwc = pct("순운전자본 / 매출", D.nwc_pct_revenue, 0.5)
        ppe = st.number_input("인수 시점 유형자산 (억원)", 0.0, 1e6, D.opening_ppe, 10.0)
        tax = pct("법인세율", D.tax_rate)
    with st.expander("거래", expanded=True):
        entry = st.number_input("Entry EV/EBITDA (x)", 1.0, 30.0, D.entry_multiple, 0.25)
        exit_ = st.number_input("Exit EV/EBITDA (x)", 1.0, 30.0, D.exit_multiple, 0.25)
        tfee = pct("거래 수수료 (EV 대비)", D.transaction_fee_pct, 0.1)
        ffee = pct("금융 수수료 (차입금 대비)", D.financing_fee_pct, 0.1)
        mcash = st.number_input("최소 보유현금 (억원)", 0.0, 1e5, D.min_cash, 5.0)
    with st.expander("인수금융", expanded=True):
        smult = st.number_input("선순위 / EBITDA (x)", 0.0, 10.0, D.senior_multiple, 0.25)
        srate = pct("선순위 금리", D.senior_rate, 0.25)
        samort = pct("선순위 연간 의무상환", D.senior_amort, 1.0)
        sweep = pct("Cash sweep 비율", D.cash_sweep, 5.0)
        jmult = st.number_input("후순위 / EBITDA (x)", 0.0, 10.0, D.sub_multiple, 0.25)
        jrate = pct("후순위 금리", D.sub_rate, 0.25)
    with st.expander("DCF"):
        wacc = pct("WACC", D.wacc, 0.25)
        tg = pct("영구성장률", D.terminal_growth, 0.25)

st.markdown("**연도별 영업 가정** — 표에서 바로 수정할 수 있습니다 (행을 추가·삭제하면 보유기간이 바뀝니다)")
plan = st.data_editor(
    pd.DataFrame({"연차": [f"{i + 1}년차" for i in range(D.years)],
                  "매출 성장률 (%)": [g * 100 for g in D.revenue_growth],
                  "EBITDA 마진 (%)": [m * 100 for m in D.ebitda_margin]}),
    num_rows="dynamic", hide_index=True, width="stretch", key="plan",
)
plan = plan.dropna(subset=["매출 성장률 (%)", "EBITDA 마진 (%)"])

inp = LBOInputs(
    company_name=name, ltm_revenue=rev, ltm_ebitda_margin=margin0,
    revenue_growth=[float(x) / 100 for x in plan["매출 성장률 (%)"]],
    ebitda_margin=[float(x) / 100 for x in plan["EBITDA 마진 (%)"]],
    da_pct_revenue=da, capex_pct_revenue=capex, nwc_pct_revenue=nwc, opening_ppe=ppe, tax_rate=tax,
    entry_multiple=entry, exit_multiple=exit_, transaction_fee_pct=tfee, financing_fee_pct=ffee,
    min_cash=mcash, senior_multiple=smult, senior_rate=srate, senior_amort=samort, cash_sweep=sweep,
    sub_multiple=jmult, sub_rate=jrate, wacc=wacc, terminal_growth=tg,
)
errs = inp.validate()
if errs:
    for e in errs:
        st.error(e)
    st.stop()


@st.cache_data(show_spinner=False)
def compute(params: dict):
    p = LBOInputs(**params)
    r = run_lbo(p)
    ent = [p.entry_multiple + d for d in (-1.0, -0.5, 0, 0.5, 1.0)]
    ext = [p.exit_multiple + d for d in (-1.0, -0.5, 0, 0.5, 1.0)]
    ws = [p.wacc + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    gs = [p.terminal_growth + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    return (r.sources_uses, r.rows, r.returns, r.bridge, r.dcf, r.warnings,
            (ent, ext, irr_grid(p, ent, ext)), (ws, gs, dcf_grid(p, ws, gs)),
            to_excel_bytes(p, r))


su, R, ret, bridge, dcf, warns, igrid, dgrid, xlsx = compute(asdict(inp))
H = inp.years

c = st.columns(4)
c[0].metric("IRR", f"{ret['irr'] * 100:.1f}%" if ret["irr"] is not None else "n/a")
c[1].metric("MOIC", f"{ret['moic']:.2f}x")
c[2].metric("총차입/EBITDA", f"{ret['entry_leverage']:.2f}x", f"회수 시 {ret['exit_leverage']:.2f}x", delta_color="off")
c[3].metric("최저 이자보상배율", f"{ret['min_int_cover']:.2f}x")
c = st.columns(4)
c[0].metric("스폰서 출자", f"{su['sponsor_equity']:,.0f} 억원")
c[1].metric("Exit 지분가치", f"{ret['exit_equity']:,.0f} 억원")
c[2].metric("DCF 기업가치 (영구성장)", f"{dcf['ev_gordon']:,.0f} 억원",
            f"인수 EV 대비 {-dcf['premium_vs_gordon'] * 100:+.1f}%", delta_color="off")
c[3].metric("대차 검증", "일치 ✓" if ret["max_balance_diff"] < 1e-6 else f"오차 {ret['max_balance_diff']:.4f}")
for w in warns:
    st.warning(w)

b1, b2, _ = st.columns([1, 1, 2])
b1.download_button("📥 Excel 모델 (수식 포함)", xlsx, "lbo_dcf_model.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
author = st.session_state.get("memo_author", "작성자")
b2.download_button("📝 투자심의 요약 (Word)", to_docx_bytes(inp, run_lbo(inp), author), "IC_memo.docx",
                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

t1, t2, t3, t4, t5, t6 = st.tabs(["거래 구조·수익률", "재무제표", "인수금융", "DCF", "민감도", "방법론"])

with t1:
    a, b = st.columns(2)
    with a:
        st.markdown("**Sources & Uses (억원)**")
        st.dataframe(pd.DataFrame({
            "Sources": ["선순위 대출", "후순위 대출", "스폰서 출자", "합계"],
            "금액": [su["senior"], su["sub"], su["sponsor_equity"], su["sources_total"]],
        }).style.format({"금액": "{:,.1f}"}), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame({
            "Uses": ["인수 EV", "거래 수수료", "금융 수수료", "재무상태표 현금", "합계"],
            "금액": [su["purchase_ev"], su["transaction_fee"], su["financing_fee"], su["cash_to_bs"], su["uses_total"]],
        }).style.format({"금액": "{:,.1f}"}), hide_index=True, width="stretch")
    with b:
        st.markdown("**지분가치 증가 분해 (억원)**")
        steps = [("출자", su["sponsor_equity"])] + [(k, v) for k, v in bridge.items() if not k.startswith("합계")]
        rows, cum = [], 0.0
        for i, (k, v) in enumerate(steps):
            start, end = (0, v) if i == 0 else (cum, cum + v)
            rows.append({"항목": k, "시작": start, "끝": end, "금액": v,
                         "구분": "출자" if i == 0 else ("증가" if v >= 0 else "감소")})
            cum = end if i else v
        rows.append({"항목": "Exit 지분가치", "시작": 0, "끝": cum, "금액": cum, "구분": "회수"})
        wf = pd.DataFrame(rows)
        order = wf["항목"].tolist()
        chart = alt.Chart(wf).mark_bar(cornerRadius=3).encode(
            x=alt.X("항목:N", sort=order, title=None, axis=alt.Axis(labelAngle=-25, labelOverlap=False, labelLimit=140)),
            y=alt.Y("시작:Q", title="억원"), y2="끝:Q",
            color=alt.Color("구분:N", scale=alt.Scale(domain=["출자", "증가", "감소", "회수"],
                                                       range=[GRAY, BLUE, ORANGE, AQUA]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["항목", alt.Tooltip("금액:Q", format=",.1f")])
        st.altair_chart(chart.properties(height=320), width="stretch")
    st.text_input("투자심의 요약 작성자", key="memo_author", placeholder="이름을 넣으면 Word 문서에 표시됩니다")

years = ["LTM"] + [f"{t}년차" for t in range(1, H + 1)]


def table(spec):
    df = pd.DataFrame({lab: R[k] for k, lab in spec}, index=years).T
    return df


with t2:
    st.markdown("**손익계산서**")
    st.dataframe(table([("revenue", "매출"), ("ebitda", "EBITDA"), ("da", "감가상각비"), ("ebit", "EBIT"),
                        ("interest", "이자비용"), ("ebt", "법인세차감전이익"), ("tax", "법인세"),
                        ("net_income", "당기순이익")]).style.format("{:,.1f}"), width="stretch")
    st.markdown("**현금흐름표**")
    st.dataframe(table([("net_income", "당기순이익"), ("da", "감가상각비"), ("d_nwc", "순운전자본 증가"),
                        ("cfo", "영업활동현금흐름"), ("capex", "CAPEX"), ("fcf_pre_debt", "부채상환 전 현금흐름"),
                        ("mandatory", "의무상환"), ("sweep", "Cash sweep")]).style.format("{:,.1f}"), width="stretch")
    st.markdown("**재무상태표**")
    st.dataframe(table([("cash", "현금"), ("nwc", "순운전자본"), ("ppe", "유형자산"), ("goodwill", "영업권"),
                        ("total_assets", "자산 총계"), ("senior", "선순위 대출"), ("sub", "후순위 대출"),
                        ("equity", "자본"), ("total_le", "부채·자본 총계"), ("balance_check", "대차 검증")])
                 .style.format("{:,.1f}"), width="stretch")

with t3:
    debt = pd.concat([
        pd.DataFrame({"연차": years, "구분": "선순위", "억원": R["senior"]}),
        pd.DataFrame({"연차": years, "구분": "후순위", "억원": R["sub"]}),
    ])
    st.altair_chart(alt.Chart(debt).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("연차:N", sort=years, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("억원:Q", stack=True), color=alt.Color("구분:N", scale=alt.Scale(range=[BLUE, ORANGE]),
                                                     legend=alt.Legend(orient="top", title=None)),
        tooltip=["연차", "구분", alt.Tooltip("억원:Q", format=",.1f")]).properties(height=300), width="stretch")
    st.caption("선순위는 의무상환 + cash sweep으로 줄고, 후순위는 회수 시점에 일시상환합니다.")
    st.dataframe(table([("lev_total", "총차입/EBITDA"), ("lev_senior", "선순위/EBITDA"),
                        ("int_cover", "이자보상배율")]).style.format("{:.2f}x"), width="stretch")

with t4:
    a, b = st.columns(2)
    a.metric("기업가치 — 영구성장법", f"{dcf['ev_gordon']:,.0f} 억원", f"내재 EV/EBITDA {dcf['implied_multiple_gordon']:.1f}x", delta_color="off")
    b.metric("기업가치 — Exit 배수법", f"{dcf['ev_exit']:,.0f} 억원", f"내재 EV/EBITDA {dcf['implied_multiple_exit']:.1f}x", delta_color="off")
    comp = pd.DataFrame({"방법": ["인수 EV", "DCF 영구성장법", "DCF Exit 배수법"],
                         "억원": [su["purchase_ev"], dcf["ev_gordon"], dcf["ev_exit"]]})
    st.altair_chart(alt.Chart(comp).mark_bar(cornerRadius=3, height=22).encode(
        y=alt.Y("방법:N", sort=None, title=None), x=alt.X("억원:Q"),
        color=alt.Color("방법:N", scale=alt.Scale(domain=["인수 EV", "DCF 영구성장법", "DCF Exit 배수법"], range=[GRAY, BLUE, AQUA]), legend=None),
        tooltip=["방법", alt.Tooltip("억원:Q", format=",.0f")]).properties(height=160), width="stretch")
    st.caption(f"잔존가치 비중(영구성장법) {dcf['tv_share_gordon']:.0%} · WACC {inp.wacc:.2%}, 영구성장률 {inp.terminal_growth:.2%}")
    ws, gs, g = dgrid
    st.markdown("**기업가치 민감도 (억원) — 행: WACC, 열: 영구성장률**")
    st.dataframe(pd.DataFrame(g, index=[f"{w:.2%}" for w in ws], columns=[f"{x:.2%}" for x in gs])
                 .style.format("{:,.0f}", na_rep="–"), width="stretch")

with t5:
    ent, ext, g = igrid
    st.markdown("**IRR — 행: Entry 배수, 열: Exit 배수**")
    st.dataframe(pd.DataFrame(g, index=[f"{e:.2f}x" for e in ent], columns=[f"{x:.2f}x" for x in ext])
                 .style.format("{:.1%}", na_rep="–"), width="stretch")
    st.caption("대각선(Entry = Exit)은 배수 변화 없이 EBITDA 성장과 부채 상환만으로 얻는 수익률입니다.")

with t6:
    st.markdown(Path(__file__).resolve().parents[1].joinpath("docs", "LBO_DCF_GUIDE.md").read_text(encoding="utf-8"))

st.divider()
st.caption("교육·참고용 가상 예시이며 투자 권유나 자문이 아닙니다. 실제 딜 수치·문서를 입력하지 마세요. "
           "· [GitHub 소스](https://github.com/BryanBYChoi/infra-deal-lab)")
