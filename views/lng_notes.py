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
from dealab.research.lng import (  # noqa: E402
    LNG_DATA_DIR, LNG_DISCLAIMER, book_memo_archive, chapter_archive, lng_newsletter_markdown, load_lng_notes,
)

BLUE = "#257de0"
MARKER = re.compile(r"<!--\s*(chart:[\w-]+)\s*-->")

st.title("🚢 LNG 밸류체인 리서치 노트")
st.caption("생산·액화부터 해상운송, 터미널·유통, LNG 벙커링, 연료 규제까지 LNG 밸류체인 동향을 격주로 정리합니다. "
           "각 호 끝의 '개정 메모'는 『LNG 밸류체인』 개정 작업용 기록입니다.")

try:
    NOTES = load_lng_notes()
except NoteError as e:
    st.error(f"노트 파일 형식 오류: {e}")
    st.stop()
if not NOTES:
    st.info("아직 발간된 노트가 없습니다.")
    st.stop()
CHARTS = json.loads((LNG_DATA_DIR / "charts.json").read_text(encoding="utf-8"))

with st.sidebar:
    st.header("아카이브")
    query = st.text_input("검색", placeholder="예: 카타르, 벙커링, IMO", key="lng_q")
    tags = st.multiselect("태그", all_tags(NOTES), key="lng_tags")
    shown = filter_notes(NOTES, tags, query)
    if not shown:
        st.info("조건에 맞는 노트가 없습니다.")
        st.stop()
    pick = st.radio("호 선택", range(len(shown)), format_func=lambda i: shown[i].label, key="lng_pick")
    st.caption(f"전체 {len(NOTES)}호 · 표시 {len(shown)}호")
    st.download_button("📚 개정 메모 장별 누적본", chapter_archive(NOTES),
                       file_name="LNG밸류체인_개정메모_장별누적본.md", mime="text/markdown",
                       help="모든 호의 개정 메모를 책의 장(I~V, VI 신설 후보) 순서로 모은 파일입니다.")
    st.download_button("🗂️ 개정 메모 호별 누적본", book_memo_archive(NOTES),
                       file_name="LNG밸류체인_개정메모_호별누적본.md", mime="text/markdown",
                       help="모든 호의 개정 메모를 발간 순서대로 모은 파일입니다.")

note = shown[pick]
st.subheader(note.title)
st.markdown(f"**Vol.{note.issue}** · {note.date:%Y년 %m월 %d일} · " + " ".join(f"`{t}`" for t in note.tags))
st.info(note.summary)


def render_chart(name: str):
    meta = CHARTS.get(name)
    if not meta:
        st.warning(f"차트 데이터 '{name}'를 찾을 수 없습니다.")
        return
    df = pd.read_csv(LNG_DATA_DIR / f"{name}.csv", dtype={"label": str})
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
st.caption(LNG_DISCLAIMER)
st.download_button("📨 발행용 마크다운 내려받기", lng_newsletter_markdown(note),
                   file_name=f"{note.slug}.md", mime="text/markdown")
