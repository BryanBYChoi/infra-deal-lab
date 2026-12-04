"""LNG 밸류체인 리서치 노트 — 해상풍력·ESS 노트와 같은 형식을 별도 시리즈로 관리합니다.

노트: research/lng/notes/YYYY-MM-DD-주제.md (격주 발간, 1호 = 1파일)
차트: research/lng/data/이름.csv (label,value) + research/lng/data/charts.json
형식·검증은 dealab.research.notes를 그대로 사용합니다.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

from dealab.research.notes import Note, load_notes

ROOT = Path(__file__).resolve().parents[2]
LNG_NOTES_DIR = ROOT / "research" / "lng" / "notes"
LNG_DATA_DIR = ROOT / "research" / "lng" / "data"
LNG_APP_URL = "https://infra-deal-lab-bryan.streamlit.app/lng_notes"
BOOK_SECTION = "## 『LNG 밸류체인』 개정 메모"

# 개정 메모의 ### 소제목. I~V는 2019년판 목차의 장 제목, VI은 신설 후보.
BOOK_CHAPTERS = (
    "I. LNG 패권 도전의 시작: 미국과 러시아",
    "II. LNG붐의 선두주자: 호주",
    "III. LNG의 전통강자 카타르와 이란의 밀월",
    "IV. Small Scale LNG의 등장과 중류의 변화",
    "V. IMO 2020 규제와 LNG벙커링",
    "VI. 신설 후보: 에너지 안보와 탈탄소 전환 속의 LNG",
)
MEMO_LABELS = ("【수치】", "【사례】", "【전망 점검】", "【신규 절】")

LNG_DISCLAIMER = (
    "본 노트는 공개 자료를 바탕으로 한 LNG 산업·정책·기술 동향 정리이며, 특정 금융투자상품의 매수·매도를 "
    "권유하거나 개별적인 투자자문을 제공하지 않습니다. 가격·물량은 인용 출처 기준이며 이후 수정될 수 있습니다."
)

_MARKER = re.compile(r"\n*<!--.*?-->\n*", re.S)


def load_lng_notes(directory: Path = LNG_NOTES_DIR) -> List[Note]:
    """최신 호가 먼저 오도록 정렬. 호 번호 중복은 오류."""
    return load_notes(directory)


def strip_markers(body: str) -> str:
    return _MARKER.sub("\n\n", body).strip()


def book_memo(note: Note) -> Optional[str]:
    """본문에서 '『LNG 밸류체인』 개정 메모' 섹션만 잘라 반환 (다음 ## 제목 전까지)."""
    i = note.body.find(BOOK_SECTION)
    if i < 0:
        return None
    rest = note.body[i + len(BOOK_SECTION):]
    m = re.search(r"\n## ", rest)
    return strip_markers(rest[: m.start()] if m else rest)


def memo_by_chapter(note: Note) -> Dict[str, str]:
    """개정 메모를 ### 장 제목별로 나눔. 순서는 본문 그대로."""
    memo = book_memo(note) or ""
    out: Dict[str, str] = {}
    parts = re.split(r"^### +(.+?)\s*$", memo, flags=re.M)
    for title, text in zip(parts[1::2], parts[2::2]):
        out[title.strip()] = text.strip()
    return out


def chapter_archive(notes: List[Note]) -> str:
    """전 호의 개정 메모를 책의 장 순서로 모은 합본. 각 항목 끝에 (Vol.n, 날짜)를 붙입니다."""
    ordered = sorted(notes, key=lambda x: (x.date, x.issue))
    titles = list(BOOK_CHAPTERS)
    for n in ordered:
        titles += [t for t in memo_by_chapter(n) if t not in titles]
    lines = ["# 『LNG 밸류체인』 개정 메모 — 장별 누적본", "",
             f"*{len(ordered)}개 호 기준. 각 항목 끝의 (Vol.·날짜)는 출처 호입니다. 수치의 출처는 해당 호의 출처 섹션을 보세요.*", ""]
    for t in titles:
        items = []
        for n in ordered:
            text = memo_by_chapter(n).get(t)
            if not text:
                continue
            tag = f" (Vol.{n.issue}, {n.date:%Y.%m.%d})"
            for block in re.split(r"\n(?=- )", text):
                block = block.strip()
                if block.startswith("- "):
                    items.append(block + tag)
        lines += [f"## {t}", ""] + (items or ["- (아직 쌓인 메모가 없습니다)"]) + [""]
    return "\n".join(lines).rstrip() + "\n"


def lng_newsletter_markdown(note: Note, app_url: str = LNG_APP_URL) -> str:
    """발행용 마크다운 (본문 + 고지문, 차트 표시는 제거)."""
    parts = [f"# {note.title}", f"*LNG 밸류체인 리서치 노트 Vol.{note.issue} · {note.date:%Y.%m.%d}*",
             f"> {note.summary}", strip_markers(note.body), "---",
             f"지난 호와 차트: {app_url}", f"*{LNG_DISCLAIMER}*"]
    return "\n\n".join(parts) + "\n"


def book_memo_archive(notes: List[Note]) -> str:
    """전 호의 개정 메모를 오래된 순으로 모은 합본 (책 개정 작업용)."""
    lines = ["# 『LNG 밸류체인』 개정 메모 누적본", ""]
    for n in sorted(notes, key=lambda x: (x.date, x.issue)):
        memo = book_memo(n)
        if memo:
            lines += [f"## Vol.{n.issue} · {n.date:%Y.%m.%d} · {n.title}", "", memo, ""]
    return "\n".join(lines).rstrip() + "\n"
