import json
import re
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research import NoteError, all_tags, filter_notes  # noqa: E402
from dealab.research.shipbuilding import (  # noqa: E402
    SB_DATA_DIR, SB_DISCLAIMER, load_sb_notes, monthly_digest, months, sb_newsletter_markdown,
)

BLUE = "#257de0"
MARKER = re.compile(r"<!--\s*(chart:[\w-]+)\s*-->")

st.title("⚓ 조선·해양방산 리서치 리포트")
st.caption("한국·세계 조선산업(수주·선가·수주잔량·정책)과 해군 함정·방산 동향을 격주로 정리합니다.")

try:
    NOTES = load_sb_notes()
except NoteError as e:
    st.error(f"리포트 파일 형식 오류: {e}")
    st.stop()
if not NOTES:
    st.info("아직 발간된 리포트가 없습니다.")
    st.stop()
CHARTS = json.loads((SB_DATA_DIR / "charts.json").read_text(encoding="utf-8"))

with st.sidebar:
    st.header("아카이브")
    query = st.text_input("검색", placeholder="예: 클락슨, MASGA, 잠수함", key="sb_q")
    tags = st.multiselect("태그", all_tags(NOTES), key="sb_tags")
    shown = filter_notes(NOTES, tags, query)
    if not shown:
        st.info("조건에 맞는 리포트가 없습니다.")
        st.stop()
    pick = st.radio("호 선택", range(len(shown)), format_func=lambda i: shown[i].label, key="sb_pick")
    st.caption(f"전체 {len(NOTES)}호 · 표시 {len(shown)}호")
    st.divider()
    month = st.selectbox("월간 요약", months(NOTES), key="sb_month",
                         help="그 달에 발간된 호들의 핵심·토론 포인트·지켜볼 일정을 한 파일로 모읍니다.")
    st.download_button("🗓️ 월간 요약 내려받기", monthly_digest(NOTES, month),
                       file_name=f"조선해양방산_월간요약_{month}.md", mime="text/markdown")

note = shown[pick]
st.subheader(note.title)
st.markdown(f"**Vol.{note.issue}** · {note.date:%Y년 %m월 %d일} · " + " ".join(f"`{t}`" for t in note.tags))
st.info(note.summary)


def render_chart(name: str):
    meta = CHARTS.get(name)
    if not meta:
        st.warning(f"차트 데이터 '{name}'를 찾을 수 없습니다.")
        return
    df = pd.read_csv(SB_DATA_DIR / f"{name}.csv", dtype={"label": str})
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


for i, seg in enumerate(MARKER.split(note.body)):
    if i % 2 == 0:
        if seg.strip():
            st.markdown(re.sub(r"^(#{2,3}) ", lambda m: "#" * (len(m.group(1)) + 1) + " ", seg, flags=re.M))
    else:
        render_chart(seg.split(":", 1)[1])

st.divider()
st.caption(SB_DISCLAIMER)
st.download_button("📨 이 호 마크다운 내려받기", sb_newsletter_markdown(note),
                   file_name=f"{note.slug}.md", mime="text/markdown")
