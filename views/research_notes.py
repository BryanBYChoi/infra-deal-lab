import json
import re
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research import (  # noqa: E402
    CAP_FIXED_2026H2, CAP_FLOATING_2026H2, DISCLAIMER, NoteError, all_tags, bid_price_scenarios,
    breakeven_discount, filter_notes, load_notes, scenario_markdown, to_newsletter_markdown,
)

BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#8a8a8a"
DATA = ROOT / "research" / "data"
MARKER = re.compile(r"<!--\s*(chart:[\w-]+|model)\s*-->")

st.title("📰 해상풍력·ESS 리서치 노트")
st.caption("국내 해상풍력·ESS 정책, 입찰, 전력시장 동향을 정리하고 PF 모델과 연결해 읽는 정기 노트입니다.")

try:
    NOTES = load_notes()
except NoteError as e:
    st.error(f"노트 파일 형식 오류: {e}")
    st.stop()
CHARTS = json.loads((DATA / "charts.json").read_text(encoding="utf-8"))

with st.sidebar:
    st.header("아카이브")
    query = st.text_input("검색", placeholder="예: 상한가, 호남, DSCR")
    tags = st.multiselect("태그", all_tags(NOTES))
    shown = filter_notes(NOTES, tags, query)
    if not shown:
        st.info("조건에 맞는 노트가 없습니다.")
        st.stop()
    pick = st.radio("호 선택", range(len(shown)), format_func=lambda i: shown[i].label, key="rn_pick")
    st.caption(f"전체 {len(NOTES)}호 · 표시 {len(shown)}호")

note = shown[pick]

st.subheader(note.title)
st.markdown(f"**Vol.{note.issue}** · {note.date:%Y년 %m월 %d일} · " + " ".join(f"`{t}`" for t in note.tags))
st.info(note.summary)


def render_chart(name: str):
    meta = CHARTS.get(name)
    if not meta:
        st.warning(f"차트 데이터 '{name}'를 찾을 수 없습니다.")
        return
    df = pd.read_csv(DATA / f"{name}.csv", dtype={"label": str})
    base = alt.Chart(df).encode(
        x=alt.X("label:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("value:Q", title=meta["unit"]),
        tooltip=[alt.Tooltip("label:N", title="구분"), alt.Tooltip("value:Q", title=meta["unit"])],
    )
    bars = base.mark_bar(color=BLUE, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=38)
    text = base.mark_text(dy=-8, color="#444").encode(text=alt.Text("value:Q", format=","))
    st.markdown(f"**{meta['title']}** ({meta['unit']})")
    st.altair_chart((bars + text).properties(height=260), use_container_width=True)
    st.caption(f"출처: {meta['source']}")


def model_inputs():
    c1, c2, c3 = st.columns(3)
    kind = c1.radio("입찰 트랙 (2026 하반기 상한가)", ["고정식", "부유식"], horizontal=True, key="rn_kind")
    cap = CAP_FIXED_2026H2 if kind == "고정식" else CAP_FLOATING_2026H2
    capex = c2.slider("CAPEX (억원/MW)", 30.0, 55.0, 42.0, 0.5, key="rn_capex",
                      help="PF 모델 기본값은 42억원/MW(개발비·건설이자 포함 가정)")
    target = c3.number_input("목표 Equity IRR (%)", 0.0, 20.0, 6.0, 0.5, key="rn_target") / 100
    return kind, cap, capex, target


@st.cache_data(show_spinner=False)
def compute(cap: float, capex: float, target: float):
    return bid_price_scenarios(cap, capex_per_mw=capex), breakeven_discount(target, cap, capex)


def render_model():
    st.markdown("#### 🔗 모델 연결: 입찰가와 CAPEX가 지분수익률에 미치는 영향")
    st.caption("가상 500MW 프로젝트(PF 모델 기본값)에 상한가 대비 할인율 0~10%를 적용합니다. "
               "부채는 시나리오마다 목표 DSCR 1.30x 기준으로 다시 산정합니다.")
    kind, cap, capex, target = model_inputs()
    rows, be = compute(cap, capex, target)
    df = pd.DataFrame(rows)
    m1, m2, m3 = st.columns(3)
    m1.metric("상한가 입찰 시 Equity IRR", "n/a" if rows[0]["equity_irr"] is None else f"{rows[0]['equity_irr']:.1%}")
    m2.metric("LCOE (가상)", f"{rows[0]['lcoe']:.1f}원/kWh")
    m3.metric(f"목표 IRR {target:.1%} 유지 가능 최대 할인율",
              "달성 불가" if be is None or be < 0 else f"{be:.1%}",
              help="이 할인율보다 낮은 가격으로 입찰하면 목표 Equity IRR을 밑돕니다.")
    plot = df.assign(할인율=df["discount"], EquityIRR=df["equity_irr"])
    line = alt.Chart(plot).mark_line(color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(size=70, color=BLUE)).encode(
        x=alt.X("할인율:Q", axis=alt.Axis(format="%"), title="상한가 대비 할인율"),
        y=alt.Y("EquityIRR:Q", axis=alt.Axis(format="%"), title="Equity IRR"),
        tooltip=[alt.Tooltip("할인율:Q", format=".1%"), alt.Tooltip("bid_price:Q", title="입찰가", format=".1f"),
                 alt.Tooltip("EquityIRR:Q", format=".2%"), alt.Tooltip("debt:Q", title="부채(억원)", format=",.0f")],
    )
    rule = alt.Chart(pd.DataFrame({"y": [target]})).mark_rule(color=ORANGE, strokeDash=[5, 4]).encode(y="y:Q")
    st.altair_chart((line + rule).properties(height=280), use_container_width=True)
    st.caption("주황 점선 = 목표 Equity IRR")
    show = pd.DataFrame({
        "할인율": df["discount"].map("{:.1%}".format),
        "입찰가(원/kWh)": df["bid_price"].map("{:.1f}".format),
        "Equity IRR": df["equity_irr"].map(lambda v: "n/a" if v is None else f"{v:.1%}"),
        "Project IRR(세전)": df["project_irr"].map(lambda v: "n/a" if v is None else f"{v:.1%}"),
        "부채(억원)": df["debt"].map("{:,.0f}".format),
        "차입비율": df["gearing"].map("{:.0%}".format),
        "최소 DSCR": df["min_dscr"].map("{:.2f}x".format),
    })
    st.dataframe(show, hide_index=True, use_container_width=True)
    st.page_link("views/offshore_wind_pf.py", label="모든 가정을 바꿔 보려면 해상풍력 PF 모델 열기 →", icon="🌊")
    st.session_state["rn_export_table"] = scenario_markdown(rows, cap, capex)


for i, seg in enumerate(MARKER.split(note.body)):
    if i % 2 == 0:
        if seg.strip():
            st.markdown(re.sub(r"^(#{2,3}) ", lambda m: "#" * (len(m.group(1)) + 1) + " ", seg, flags=re.M))
    elif seg.startswith("chart:"):
        render_chart(seg.split(":", 1)[1])
    elif seg == "model" and note.model == "bid_price":
        render_model()

st.divider()
st.caption(DISCLAIMER)

extra = [st.session_state["rn_export_table"]] if note.model == "bid_price" and "rn_export_table" in st.session_state else []
clean = note.__class__(**{**note.__dict__, "body": MARKER.sub("", note.body)})
st.download_button("📨 발행용 마크다운 내려받기 (뉴스레터·블로그용)", to_newsletter_markdown(clean, extra),
                   file_name=f"{note.slug}.md", mime="text/markdown",
                   help="본문 + 현재 모델 설정의 결과표 + 고지문이 포함됩니다. 스티비·브런치·LinkedIn에 붙여 넣으세요.")
