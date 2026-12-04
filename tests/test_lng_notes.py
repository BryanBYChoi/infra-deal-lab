import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research import parse_note  # noqa: E402
from dealab.research.lng import (  # noqa: E402
    BOOK_CHAPTERS, BOOK_SECTION, LNG_DATA_DIR, book_memo, book_memo_archive, chapter_archive,
    memo_by_chapter, lng_newsletter_markdown, load_lng_notes,
)


def test_lng_notes_valid_and_sorted():
    notes = load_lng_notes()
    assert notes, "research/lng/notes에 노트가 하나 이상 있어야 합니다"
    assert [n.date for n in notes] == sorted((n.date for n in notes), reverse=True)
    charts = json.loads((LNG_DATA_DIR / "charts.json").read_text(encoding="utf-8"))
    for n in notes:
        assert "## 출처" in n.body, f"{n.slug}: 출처 섹션 필수"
        assert BOOK_SECTION in n.body, f"{n.slug}: 개정 메모 섹션 필수"
        assert "<!-- model -->" not in n.body, f"{n.slug}: LNG 노트에는 모델 표시를 쓰지 않습니다"
        for name in re.findall(r"<!--\s*chart:([\w-]+)\s*-->", n.body):
            assert name in charts and (LNG_DATA_DIR / f"{name}.csv").exists(), f"{n.slug}: 차트 {name} 데이터 없음"
    for name, meta in charts.items():
        assert {"title", "unit", "source"} <= set(meta), f"charts.json {name}: title·unit·source 필요"
        head = (LNG_DATA_DIR / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        assert head == "label,value", f"{name}.csv 첫 줄은 label,value"


def test_book_memo_and_archive():
    text = ("---\ntitle: t\ndate: 2026-12-04\nissue: 7\ntags: LNG\nsummary: s\n---\n"
            "## 이번 호 핵심\n- a\n\n" + BOOK_SECTION + "\n- 해상운송: 메모 <!-- chart:x -->\n\n## 출처\n- src\n")
    n = parse_note(text, "t")
    memo = book_memo(n)
    assert memo == "- 해상운송: 메모" and "출처" not in memo
    arc = book_memo_archive([n])
    assert arc.startswith("# ") and "Vol.7" in arc and "메모" in arc


def test_memo_uses_book_chapters():
    for n in load_lng_notes():
        chapters = memo_by_chapter(n)
        assert chapters, f"{n.slug}: 개정 메모는 ### 장 제목으로 나눠야 합니다"
        unknown = [t for t in chapters if t not in BOOK_CHAPTERS]
        assert not unknown, f"{n.slug}: BOOK_CHAPTERS에 없는 장 제목 {unknown}"


def test_chapter_archive():
    text = ("---\ntitle: t\ndate: 2026-12-04\nissue: 3\ntags: LNG\nsummary: s\n---\n" + BOOK_SECTION + "\n\n"
            f"### {BOOK_CHAPTERS[2]}\n\n- 【사례】 카타르 메모\n  이어지는 줄\n- 【수치】 둘째\n\n"
            f"### {BOOK_CHAPTERS[0]}\n\n- 【수치】 미국 메모\n\n## 출처\n- x\n")
    n = parse_note(text, "t")
    arc = chapter_archive([n])
    assert arc.index(BOOK_CHAPTERS[0]) < arc.index(BOOK_CHAPTERS[2]) < arc.index(BOOK_CHAPTERS[5])
    assert "- 【사례】 카타르 메모\n  이어지는 줄 (Vol.3, 2026.12.04)" in arc
    assert "- 【수치】 둘째 (Vol.3, 2026.12.04)" in arc
    assert "아직 쌓인 메모가 없습니다" in arc


def test_lng_newsletter():
    n = load_lng_notes()[0]
    md = lng_newsletter_markdown(n)
    assert md.startswith(f"# {n.title}") and "<!--" not in md and "투자자문을 제공하지 않습니다" in md


def test_lng_page_smoke():
    st = pytest.importorskip("streamlit.testing.v1")
    at = st.AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    at.switch_page("views/lng_notes.py").run()
    assert not at.exception, at.exception
