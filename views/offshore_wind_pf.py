import sys
from dataclasses import asdict
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dealab.pf import PFInputs, run_model, sensitivity  # noqa: E402
from dealab.pf.excel import to_excel_bytes  # noqa: E402

BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8a8a8a"
D = PFInputs()

st.title("🌊 해상풍력 PF 재무모델")
st.caption("가정을 바꾸면 부채 규모(목표 DSCR·차입비율 한도)를 다시 계산합니다. 단위: 억원 · 가상 예시")


# ------------------------------------------------------------------ 입력
def pct(label, value, step=0.1, key=None, help=None, fmt="%.2f"):
    return st.number_input(f"{label} (%)", value=round(value * 100, 4), step=step,
                           format=fmt, key=key, help=help) / 100


with st.sidebar:
    st.header("가정")
    with st.expander("프로젝트", expanded=True):
        capacity = st.number_input("설비용량 (MW)", 10.0, 3000.0, D.capacity_mw, 10.0)
        start = st.number_input("착공연도", 2024, 2040, D.construction_start_year, 1)
        c_years = st.number_input("건설기간 (년)", 1, 6, D.construction_years, 1)
        default_phase = ",".join(str(round(p * 100)) for p in D.capex_phasing) if c_years == D.construction_years \
            else ",".join([str(round(100 / c_years, 2))] * c_years)
        phase_txt = st.text_input("연도별 CAPEX 집행비율 (%, 쉼표 구분)", default_phase,
                                  help="합계 100%, 개수는 건설기간과 같아야 합니다.")
        o_years = st.number_input("운영기간 (년)", 5, 40, D.operation_years, 1)
    with st.expander("발전", expanded=True):
        cf = pct("설비이용률", D.capacity_factor, 0.5)
        avail = pct("가용률", D.availability, 0.5)
        degr = pct("연간 성능저하율", D.degradation, 0.05)
    with st.expander("수익", expanded=True):
        cprice = st.number_input("고정가격계약 단가 (원/kWh, SMP+REC)", 0.0, 500.0, D.contract_price, 1.0)
        cyears = st.number_input("고정가격계약 기간 (년)", 0, 40, D.contract_years, 1)
        cesc = pct("계약단가 연간 상승률", D.contract_escalation, 0.1)
        mprice = st.number_input("계약 종료 후 시장가격 (원/kWh)", 0.0, 500.0, D.merchant_price, 1.0)
        mesc = pct("시장가격 연간 상승률", D.merchant_escalation, 0.1)
    with st.expander("비용"):
        capex = st.number_input("MW당 CAPEX (억원/MW)", 1.0, 200.0, D.capex_per_mw, 0.5,
                                help="개발비·건설기간 이자 포함으로 단순화")
        opex = st.number_input("MW당 연간 OPEX (억원/MW/년)", 0.0, 10.0, D.opex_per_mw, 0.05)
        oesc = pct("OPEX·보험료 상승률", D.opex_escalation, 0.1)
        ins = pct("연간 보험료율 (CAPEX 대비)", D.insurance_rate, 0.05, fmt="%.3f")
    with st.expander("세무"):
        tax = pct("법인세율", D.tax_rate, 0.5)
        dep = st.number_input("감가상각 기간 (년, 정액법)", 1, 40, D.depreciation_years, 1)
    with st.expander("금융", expanded=True):
        rate = pct("대출 All-in 금리", D.interest_rate, 0.1)
        tenor = st.number_input("대출 상환기간 (운영 개시 후, 년)", 1, 40, D.debt_tenor, 1)
        dscr_t = st.number_input("목표 DSCR (x)", 1.0, 3.0, D.target_dscr, 0.05)
        gear = pct("최대 차입비율 (부채/CAPEX)", D.max_gearing, 1.0)
    with st.expander("평가"):
        disc = pct("LCOE 할인율", D.discount_rate, 0.5)
        coe = pct("자기자본비용 (Equity NPV)", D.cost_of_equity, 0.5)

try:
    phasing = [float(x) / 100 for x in phase_txt.split(",") if x.strip()]
except ValueError:
    phasing = []

inp = PFInputs(
    capacity_mw=capacity, construction_start_year=int(start), construction_years=int(c_years),
    capex_phasing=phasing, operation_years=int(o_years), capacity_factor=cf, availability=avail,
    degradation=degr, contract_price=cprice, contract_years=int(cyears), contract_escalation=cesc,
    merchant_price=mprice, merchant_escalation=mesc, capex_per_mw=capex, opex_per_mw=opex,
    opex_escalation=oesc, insurance_rate=ins, tax_rate=tax, depreciation_years=int(dep),
    interest_rate=rate, debt_tenor=int(tenor), target_dscr=dscr_t, max_gearing=gear,
    discount_rate=disc, cost_of_equity=coe,
)
errors = inp.validate()
if errors:
    for e in errors:
        st.error(e)
    st.stop()


@st.cache_data(show_spinner=False)
def compute(params: dict):
    p = PFInputs(**params)
    res = run_model(p)
    return res.rows, res.kpis, res.sizing_constraint, sensitivity(p), to_excel_bytes(p, res)


rows, k, constraint, sens, xlsx = compute(asdict(inp))


def f_pct(v):
    return "n/a" if v is None else f"{v * 100:.2f}%"


def f_x(v):
    return "n/a" if v is None else f"{v:.2f}x"


# ------------------------------------------------------------------ KPI
c = st.columns(4)
c[0].metric("Equity IRR", f_pct(k["equity_irr"]))
c[1].metric("Project IRR (세전·무차입)", f_pct(k["project_irr_pretax"]))
c[2].metric("최소 DSCR", f_x(k["min_dscr"]), help="CFADS ÷ 원리금")
c[3].metric("LLCR", f_x(k["llcr"]), help="대출기간 CFADS 현재가치 ÷ 대출 규모")
c = st.columns(4)
c[0].metric("선순위 대출", f"{k['debt']:,.0f} 억원", f"차입비율 {k['gearing'] * 100:.1f}%", delta_color="off")
c[1].metric("자기자본", f"{k['equity']:,.0f} 억원", f"총 CAPEX {k['capex_total']:,.0f} 억원", delta_color="off")
c[2].metric("LCOE", f"{k['lcoe']:,.1f} 원/kWh" if k["lcoe"] else "n/a",
            help=f"할인율 {inp.discount_rate * 100:.1f}% 기준 균등화발전원가")
c[3].metric("투자회수기간", f"{k['payback_years']:.1f} 년" if k["payback_years"] else "회수 안 됨",
            help="착공 시점부터 누적 Equity 현금흐름이 0 이상이 되는 시점")

if constraint == "DSCR":
    st.info(f"부채 규모는 **목표 DSCR {inp.target_dscr:.2f}x**에 의해 결정되었습니다 "
            f"(차입비율 {k['gearing'] * 100:.1f}% < 한도 {inp.max_gearing * 100:.0f}%).")
else:
    st.info(f"부채 규모는 **최대 차입비율 {inp.max_gearing * 100:.0f}%**에 걸렸습니다. "
            f"그래서 실제 DSCR({f_x(k['min_dscr'])})이 목표({inp.target_dscr:.2f}x)보다 높습니다.")

st.download_button("📥 Excel 모델 내려받기 (수식 포함)", xlsx,
                   file_name="offshore_wind_pf_model.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   type="primary")

# ------------------------------------------------------------------ 차트/표
df = pd.DataFrame(rows)
ops_df = df[df["ops"] == 1].copy()
tab1, tab2, tab3, tab4, tab5 = st.tabs(["CFADS vs 원리금", "DSCR", "민감도", "연간 현금흐름 표", "방법론"])

with tab1:
    long = pd.concat([
        pd.DataFrame({"연도": ops_df["year"], "항목": "CFADS", "억원": ops_df["cfads"]}),
        pd.DataFrame({"연도": ops_df["year"], "항목": "원리금", "억원": -ops_df["debt_service"]}),
    ])
    color = alt.Color("항목:N", scale=alt.Scale(domain=["CFADS", "원리금"], range=[BLUE, ORANGE]),
                      legend=alt.Legend(orient="top", title=None))
    bars = alt.Chart(long[long["항목"] == "CFADS"]).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, opacity=0.85).encode(
        x=alt.X("연도:O", title=None), y=alt.Y("억원:Q", title="억원"), color=color,
        tooltip=["연도", "항목", alt.Tooltip("억원:Q", format=",.0f")])
    line = alt.Chart(long[long["항목"] == "원리금"]).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=40)).encode(
        x="연도:O", y="억원:Q", color=color, tooltip=["연도", "항목", alt.Tooltip("억원:Q", format=",.0f")])
    st.altair_chart((bars + line).properties(height=360), width="stretch")
    st.caption("원리금은 CFADS를 목표 DSCR로 나눈 모양으로 조각화(sculpting)됩니다. 대출 상환이 끝나면 CFADS 전액이 주주 몫입니다.")

with tab2:
    ddf = ops_df.dropna(subset=["dscr"])[["year", "dscr"]].rename(columns={"year": "연도", "dscr": "DSCR"})
    base = alt.Chart(ddf).mark_line(strokeWidth=2, color=BLUE, point=alt.OverlayMarkDef(size=40, color=BLUE)).encode(
        x=alt.X("연도:O", title=None),
        y=alt.Y("DSCR:Q", scale=alt.Scale(zero=False, padding=0.1), title="DSCR (x)"),
        tooltip=["연도", alt.Tooltip("DSCR:Q", format=".2f")])
    rule = alt.Chart(pd.DataFrame({"y": [inp.target_dscr]})).mark_rule(strokeDash=[4, 4], color=GRAY).encode(y="y:Q")
    st.altair_chart((base + rule).properties(height=320), width="stretch")
    st.caption(f"점선 = 목표 DSCR {inp.target_dscr:.2f}x")

with tab3:
    sdf = pd.DataFrame(sens)
    base_irr = sdf["base_equity_irr"].iloc[0]
    tl = []
    for _, r in sdf.iterrows():
        tl.append({"변수": r["driver"], "방향": "변수 하락 (−10% / −100bp)", "변화 (%p)": (r["equity_irr_low"] - base_irr) * 100,
                   "Equity IRR": r["equity_irr_low"] * 100})
        tl.append({"변수": r["driver"], "방향": "변수 상승 (+10% / +100bp)", "변화 (%p)": (r["equity_irr_high"] - base_irr) * 100,
                   "Equity IRR": r["equity_irr_high"] * 100})
    tdf = pd.DataFrame(tl)
    order = (sdf.assign(span=(sdf["equity_irr_high"] - sdf["equity_irr_low"]).abs())
             .sort_values("span", ascending=False)["driver"].tolist())
    chart = alt.Chart(tdf).mark_bar(cornerRadius=3, height=18).encode(
        y=alt.Y("변수:N", sort=order, title=None),
        x=alt.X("변화 (%p):Q", title=f"Equity IRR 변화 (%p) · 기준 {base_irr * 100:.2f}%"),
        color=alt.Color("방향:N", scale=alt.Scale(range=[BLUE, ORANGE]), legend=alt.Legend(orient="top", title=None)),
        tooltip=["변수", "방향", alt.Tooltip("Equity IRR:Q", format=".2f", title="Equity IRR (%)"),
                 alt.Tooltip("변화 (%p):Q", format="+.2f")])
    st.altair_chart(chart.properties(height=260), width="stretch")
    st.caption("각 시나리오마다 부채 규모를 다시 산정합니다(대주단 관점의 현실적 민감도).")
    show = sdf[["driver", "equity_irr_low", "base_equity_irr", "equity_irr_high", "debt_low", "debt_high"]].copy()
    show.columns = ["변수", "IRR (하락)", "IRR (기준)", "IRR (상승)", "부채 (하락)", "부채 (상승)"]
    st.dataframe(show.style.format({c: "{:.2%}" for c in show.columns[1:4]} | {"부채 (하락)": "{:,.0f}", "부채 (상승)": "{:,.0f}"}),
                 hide_index=True, width="stretch")

with tab4:
    labels = {
        "gen_mwh": "발전량 (MWh)", "price": "단가 (원/kWh)", "revenue": "매출", "opex": "OPEX",
        "insurance": "보험료", "ebitda": "EBITDA", "capex": "CAPEX", "tax": "법인세", "cfads": "CFADS",
        "drawdown": "대출 인출", "interest": "이자", "principal": "원금상환", "debt_close": "대출잔액",
        "dscr": "DSCR", "equity_cf": "Equity CF", "cum_equity_cf": "누적 Equity CF",
    }
    tbl = df.set_index("year")[list(labels)].rename(columns=labels).T
    st.dataframe(tbl.style.format("{:,.1f}", na_rep="–"), width="stretch", height=600)

with tab5:
    st.markdown(Path(__file__).resolve().parents[1].joinpath("docs", "PF_MODEL_GUIDE.md").read_text(encoding="utf-8"))

st.divider()
st.caption("교육·참고용 가상 예시이며 투자 권유나 자문이 아닙니다. 실제 사업 수치·문서를 입력하지 마세요. "
           "· [GitHub 소스](https://github.com/BryanBYChoi/infra-deal-lab)")
