import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research import parse_note  # noqa: E402
from dealab.research.shipbuilding import (  # noqa: E402
    REQUIRED_SECTIONS, SB_DATA_DIR, load_sb_notes, monthly_digest, months, sb_newsletter_markdown, section,
)

BANNED = ("해운저널", "읽기모임")  # 리포트에 특정 모임 이름을 쓰지 않음


def test_sb_notes_valid():
    notes = load_sb_notes()
    assert notes, "research/shipbuilding/notes에 리포트가 하나 이상 있어야 합니다"
    assert [n.date for n in notes] == sorted((n.date for n in notes), reverse=True)
    charts = json.loads((SB_DATA_DIR / "charts.json").read_text(encoding="utf-8"))
    for n in notes:
        for h in REQUIRED_SECTIONS:
            assert h + "\n" in n.body, f"{n.slug}: '{h}' 섹션 필수"
        full = n.title + n.summary + n.body + ",".join(n.tags)
        assert not any(b in full for b in BANNED), f"{n.slug}: 모임 이름 표기 금지"
        assert "<!-- model -->" not in n.body
        for name in re.findall(r"<!--\s*chart:([\w-]+)\s*-->", n.body):
            assert name in charts and (SB_DATA_DIR / f"{name}.csv").exists(), f"{n.slug}: 차트 {name} 데이터 없음"
    for name, meta in charts.items():
        assert {"title", "unit", "source"} <= set(meta)
        head = (SB_DATA_DIR / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        assert head == "label,value"


def _note(day, issue):
    return parse_note(f"---\ntitle: t{issue}\ndate: 2027-01-{day:02d}\nissue: {issue}\ntags: 조선\nsummary: s\n---\n"
                      f"## 이번 호 핵심\n- 핵심{issue}\n\n## 토론 포인트\n- 질문{issue}\n\n"
                      f"## 다음 호까지 지켜볼 일정\n- 일정{issue}\n\n## 출처\n- x\n", f"n{issue}")


def test_monthly_digest():
    feb = parse_note("---\ntitle: t\ndate: 2027-02-10\nissue: 3\ntags: a\nsummary: s\n---\n## 출처\n- x\n", "n3")
    notes = [_note(10, 1), _note(24, 2), feb]
    assert months(notes) == ["2027-02", "2027-01"]
    d = monthly_digest(notes, "2027-01")
    assert "Vol.1" in d and "Vol.2" in d and "Vol.3" not in d
    assert d.index("핵심1") < d.index("핵심2") < d.index("## 토론 포인트") < d.index("질문1")
    assert not any(b in d for b in BANNED)
    assert section(notes[0], "## 토론 포인트") == "- 질문1"
    assert "없습니다" in monthly_digest(notes, "2026-01")


def test_sb_newsletter():
    n = load_sb_notes()[0]
    md = sb_newsletter_markdown(n)
    assert md.startswith(f"# {n.title}") and "<!--" not in md and "투자자문을 제공하지 않습니다" in md


def test_sb_page_smoke():
    st = pytest.importorskip("streamlit.testing.v1")
    at = st.AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    at.switch_page("views/shipbuilding_reports.py").run()
    assert not at.exception, at.exception
