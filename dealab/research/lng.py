"""LNG 밸류체인 리서치 노트 — 해상풍력·ESS 노트와 같은 형식을 별도 시리즈로 관리합니다.

노트: research/lng/notes/YYYY-MM-DD-주제.md (격주 발간, 1호 = 1파일)
차트: research/lng/data/이름.csv (label,value) + research/lng/data/charts.json
형식·검증은 dealab.research.notes를 그대로 사용합니다.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from dealab.research.notes import Note, load_notes

ROOT = Path(__file__).resolve().parents[2]
LNG_NOTES_DIR = ROOT / "research" / "lng" / "notes"
LNG_DATA_DIR = ROOT / "research" / "lng" / "data"
LNG_APP_URL = "https://infra-deal-lab-bryan.streamlit.app/lng_notes"
BOOK_SECTION = "## 『LNG 밸류체인』 개정 메모"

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
