import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research.cite import (  # noqa: E402
    Citation, article_footnote, bibliography, collect, crossref_lookup, footnote, footnote_list,
    is_secondary, note_source_line, parse_source_line, summary, to_csv, validate,
)


def test_parse_full_line():
    c = parse_source_line("- gCaptain(Bloomberg), 「Qatar LNG Loadings Pick Up」, 2026. 11. 10. (요지) <https://gcaptain.com/a>")
    assert (c.publisher, c.via, c.title) == ("gCaptain", "Bloomberg", "Qatar LNG Loadings Pick Up")
    assert (c.year, c.month, c.day) == (2026, 11, 10)
    assert c.url == "https://gcaptain.com/a" and c.note == "요지"
    assert not c.domestic and is_secondary(c)
    assert footnote(c) == "*gCaptain*, “Qatar LNG Loadings Pick Up”, <https://gcaptain.com/a>, 2026. 11. 10."


def test_domestic_and_issues():
    c = parse_source_line("- 파이낸셜뉴스, 「삼성重 LNG운반선 3424억 수주」, 2026. 11. 16.")
    assert c.domestic and footnote(c).startswith("파이낸셜뉴스, “삼성重")
    levels = [a for a, _ in validate(c)]
    assert "경고" in levels  # 주소 없음
    assert "오류" not in levels


def test_english_name_is_not_secondary():
    c = parse_source_line("- 서울경제(Seoul Economic Daily), 「Korea Joins Race」, 2026. 11. 9.")
    assert c.publisher == "서울경제" and not is_secondary(c)


def test_press_release_and_year_only():
    c = parse_source_line("- Eni 보도자료, 「FID for Argentina LNG」, 2026. 11. 30.")
    assert c.publisher == "Eni" and c.kind == "보도자료"
    y = parse_source_line("- SteelOrbis, 「Japanese shipbuilders」, 2026.")
    assert y.year == 2026 and y.month is None
    assert any("월·일" in b for _, b in validate(y))


def test_untitled_and_wiki_and_future_date():
    c = parse_source_line("- S&P Global, EU 수입 금지 최종 승인 보도, 2026. 1. 26.")
    assert not c.title_quoted and c.title.startswith("EU")
    w = parse_source_line("- Wikipedia, 「2026 crisis」, 2026. 12. 1.")
    w.note_date = date(2026, 11, 30)
    msgs = " ".join(b for _, b in validate(w))
    assert "백과사전" in msgs and "늦습니다" in msgs


def test_collect_series_and_outputs():
    cites = collect(["LNG 밸류체인 리서치 노트", "조선·해양방산 리서치 리포트"])
    assert len(cites) > 10
    s = summary(cites)
    assert s["오류"] == 0, [c.raw for c in cites if any(a == "오류" for a, _ in c.issues)]
    fl = footnote_list(cites)
    assert "앞의 글(주 " in fl  # 두 시리즈에 같은 기사가 있음
    bib = bibliography(cites)
    assert bib.index("**국내**") < bib.index("**외국**")
    assert to_csv(cites).splitlines()[0].startswith("series,issue")
    assert all(note_source_line(c).startswith("- ") for c in cites)


def test_crossref_offline():
    payload = {"message": {"author": [{"given": "A", "family": "Kim"}], "title": ["Ship finance"],
                           "container-title": ["Maritime Policy & Management"], "volume": "47", "issue": "2",
                           "page": "1-20", "issued": {"date-parts": [[2020, 3]]}}}
    c = crossref_lookup("10.1000/x", fetch=lambda url: json.dumps(payload).encode())
    assert article_footnote(c, "5") == "A Kim, “Ship finance” *Maritime Policy & Management*, Vol. 47, No. 2, pp. 1-20, 2020, p. 5."


def test_citation_dataclass_dict():
    c = Citation(raw="x", publisher="뉴시스", title="t", year=2026, month=1, day=2)
    d = c.to_dict()
    assert d["footnote"] == "뉴시스, “t”, 2026. 1. 2." and d["domestic"]
