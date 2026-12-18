import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research import NoteError  # noqa: E402
from dealab.research.cite import (  # noqa: E402
    SERIES, article_footnote, bibliography, check_url, collect, crossref_lookup, footnote, footnote_list,
    note_source_line, parse_source_line, summary, to_csv, validate,
)

st.title("📚 인용생성기")
st.caption("LNG 밸류체인 노트와 조선·해양방산 리포트의 '출처'를 학술지 각주·참고문헌 형식으로 바꾸고, "
           "빠진 정보(주소·날짜·제목)와 2차 인용을 점검합니다. 형식 기준은 「선박건조금융법정책연구」 작성요령 11·12항입니다.")

tab_notes, tab_one, tab_doi = st.tabs(["노트 출처 정리", "직접 입력", "DOI로 논문 찾기"])

LEVEL_ICON = {"오류": "🔴", "경고": "🟡", "확인": "🔵"}

with tab_notes:
    names = st.multiselect("시리즈", list(SERIES), default=list(SERIES)[:2])
    try:
        cites = collect(names)
    except NoteError as e:
        st.error(f"노트 파일 형식 오류: {e}")
        st.stop()
    if not cites:
        st.info("선택한 시리즈에 출처가 없습니다.")
        st.stop()

    issues_avail = sorted({(c.series, c.issue) for c in cites}, key=lambda x: (x[0], -(x[1] or 0)))
    pick = st.multiselect("호 선택(비우면 전체)", [f"{s} Vol.{i}" for s, i in issues_avail])
    if pick:
        cites = [c for c in cites if f"{c.series} Vol.{c.issue}" in pick]

    s = summary(cites)
    cols = st.columns(5)
    for col, k in zip(cols, ["전체", "오류", "경고", "확인", "주소 없음"]):
        col.metric(k, s[k])

    only_problem = st.checkbox("문제가 있는 출처만 보기", value=False)
    rows = []
    for c in cites:
        if only_problem and not any(lvl in ("오류", "경고") for lvl, _ in c.issues):
            continue
        rows.append({
            "시리즈": c.series, "호": c.issue, "매체": c.publisher, "원출처": c.via, "제목": c.title,
            "날짜": c.date_text, "구분": c.kind, "국내": "국내" if c.domestic else "외국",
            "점검": " / ".join(f"{LEVEL_ICON[a]} {b}" for a, b in c.issues),
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    st.subheader("각주 (작성요령 11항)")
    st.caption("같은 기사를 다시 인용하면 '앞의 글(주 n)'로 줄입니다. *이탤릭* 표시는 영문 게재지입니다.")
    fn = footnote_list(cites)
    st.code(fn, language="markdown")

    st.subheader("참고문헌 (작성요령 12항)")
    bib = bibliography(cites)
    st.markdown(bib)

    st.subheader("노트에 다시 붙일 출처 줄")
    st.caption("주소를 채운 뒤 노트 파일의 '## 출처'에 그대로 붙이면 다음부터 경고가 사라집니다.")
    st.code("\n".join(note_source_line(c) for c in cites), language="markdown")

    d1, d2, d3 = st.columns(3)
    d1.download_button("각주 (.md)", fn, "footnotes.md", "text/markdown")
    d2.download_button("참고문헌 (.md)", bib, "bibliography.md", "text/markdown")
    d3.download_button("출처 표 (.csv)", to_csv(cites).encode("utf-8-sig"), "citations.csv", "text/csv")

    with st.expander("주소 연결 확인 (주소가 있는 출처만)"):
        with_url = [c for c in cites if c.url]
        if not with_url:
            st.info("아직 주소가 적힌 출처가 없습니다. 출처 줄 끝에 <https://...>를 붙여 주세요.")
        elif st.button(f"{len(with_url)}개 주소 확인"):
            res = []
            for c in with_url:
                ok, code = check_url(c.url)
                res.append({"제목": c.title, "주소": c.url, "결과": "✅" if ok else "❌", "응답": code})
            st.dataframe(pd.DataFrame(res), width="stretch", hide_index=True)

with tab_one:
    st.caption("노트와 같은 형식으로 한 줄에 하나씩 붙여 넣으세요.  \n"
               "예: `파이낸셜뉴스, 「삼성重 LNG운반선 3424억 수주」, 2026. 11. 16. <https://www.fnnews.com/...>`")
    text = st.text_area("출처", height=160)
    page = st.text_input("면수(선택)", placeholder="예: 3면")
    if text.strip():
        for line in [x for x in text.splitlines() if x.strip()]:
            c = parse_source_line(line)
            c.issues = validate(c)
            st.markdown(f"**각주**: {footnote(c, page)}")
            for a, b in c.issues:
                st.markdown(f"{LEVEL_ICON[a]} {b}")
            st.divider()

with tab_doi:
    st.caption("외국 학술논문은 DOI로 Crossref의 서지를 받아 작성요령 (나) 2) 형식으로 만듭니다. "
               "국내 논문은 KCI(kci.go.kr)에서 서지를 확인하세요.")
    doi = st.text_input("DOI", placeholder="예: 10.1016/j.enpol.2020.111234")
    dpage = st.text_input("인용 면수(선택)", key="doi_page")
    if doi and st.button("조회"):
        try:
            c = crossref_lookup(doi.strip())
            st.markdown(f"**각주**: {article_footnote(c, dpage)}")
            st.json(json.loads(json.dumps({"필자": c.publisher, "제목": c.title, "게재지": c.via,
                                           "권호·면": c.note, "연도": c.year, "주소": c.url})))
        except Exception as e:  # 네트워크·DOI 오류
            st.error(f"조회하지 못했습니다: {e}")
