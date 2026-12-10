"""조선·해양방산 리서치 리포트 — 한국·세계 조선산업과 해군 함정·방산 동향을 격주로 정리하는 시리즈.

리포트: research/shipbuilding/notes/YYYY-MM-DD-주제.md (격주 발간, 1호 = 1파일)
차트: research/shipbuilding/data/이름.csv (label,value) + research/shipbuilding/data/charts.json
형식·검증은 dealab.research.notes를 그대로 사용합니다.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from dealab.research.lng import strip_markers
from dealab.research.notes import Note, load_notes

ROOT = Path(__file__).resolve().parents[2]
SB_NOTES_DIR = ROOT / "research" / "shipbuilding" / "notes"
SB_DATA_DIR = ROOT / "research" / "shipbuilding" / "data"
SB_APP_URL = "https://infra-deal-lab-bryan.streamlit.app/shipbuilding_reports"
SERIES_NAME = "조선·해양방산 리서치 리포트"
REQUIRED_SECTIONS = ("## 이번 호 핵심", "## 토론 포인트", "## 다음 호까지 지켜볼 일정", "## 출처")

SB_DISCLAIMER = (
    "본 리포트는 공개 자료를 바탕으로 한 조선·해양방산 산업 동향 정리이며, 특정 금융투자상품의 매수·매도를 "
    "권유하거나 개별적인 투자자문을 제공하지 않습니다. 수치는 인용 출처 기준이며 이후 수정될 수 있습니다."
)


def load_sb_notes(directory: Path = SB_NOTES_DIR) -> List[Note]:
    """최신 호가 먼저 오도록 정렬. 호 번호 중복은 오류."""
    return load_notes(directory)


def section(note: Note, heading: str) -> Optional[str]:
    """'## 제목' 섹션 본문(다음 ## 전까지). 없으면 None."""
    i = note.body.find(heading + "\n")
    if i < 0:
        return None
    rest = note.body[i + len(heading):]
    m = re.search(r"\n## ", rest)
    return strip_markers(rest[: m.start()] if m else rest)


def sb_newsletter_markdown(note: Note, app_url: str = SB_APP_URL) -> str:
    """배포용 마크다운 (본문 + 고지문, 차트 표시는 제거)."""
    parts = [f"# {note.title}", f"*{SERIES_NAME} Vol.{note.issue} · {note.date:%Y.%m.%d}*",
             f"> {note.summary}", strip_markers(note.body), "---",
             f"지난 호와 차트: {app_url}", f"*{SB_DISCLAIMER}*"]
    return "\n\n".join(parts) + "\n"


def months(notes: List[Note]) -> List[str]:
    """노트가 있는 'YYYY-MM' 목록 (최근 순)."""
    return sorted({f"{n.date:%Y-%m}" for n in notes}, reverse=True)


def monthly_digest(notes: List[Note], month: str) -> str:
    """해당 월(YYYY-MM)에 발간된 호들의 핵심·토론 포인트·일정을 모은 월간 요약 (발표 준비용)."""
    picked = sorted((n for n in notes if f"{n.date:%Y-%m}" == month), key=lambda n: (n.date, n.issue))
    y, m = month.split("-")
    lines = [f"# {SERIES_NAME} — {int(y)}년 {int(m)}월 요약", ""]
    if not picked:
        return "\n".join(lines + ["해당 월에 발간된 호가 없습니다.", ""])
    lines += ["이번 달 발간 호: " + ", ".join(f"Vol.{n.issue}({n.date:%m.%d}) {n.title}" for n in picked), ""]
    for heading, label in (("## 이번 호 핵심", "핵심"), ("## 토론 포인트", "토론 포인트"),
                           ("## 다음 호까지 지켜볼 일정", "지켜볼 일정")):
        lines += [f"## {label}", ""]
        for n in picked:
            text = section(n, heading)
            if text:
                lines += [f"### Vol.{n.issue} ({n.date:%m.%d})", "", text, ""]
    lines += ["---", f"원문·차트: {SB_APP_URL}", f"*{SB_DISCLAIMER}*"]
    return "\n".join(lines).rstrip() + "\n"
