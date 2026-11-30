"""리서치 노트 저장소 — research/notes/*.md 파일을 읽어 목록·본문으로 제공합니다.

노트 파일 형식 (맨 위 front matter + 마크다운 본문):

    ---
    title: 해상풍력 연 4GW 시대와 ESS 3차 중앙계약시장
    date: 2026-11-30
    issue: 1
    tags: 해상풍력, ESS, 정책, 입찰
    summary: 한두 문장 요약
    model: bid_price            # (선택) 페이지에서 연결할 모델 시나리오 이름
    ---
    본문(마크다운)...

외부 라이브러리 없이 동작하도록 front matter는 `key: value` 한 줄 형식만 지원합니다.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

NOTES_DIR = Path(__file__).resolve().parents[2] / "research" / "notes"
REQUIRED = ("title", "date", "issue", "tags", "summary")

DISCLAIMER = (
    "본 노트는 공개 자료를 바탕으로 한 산업·정책 분석이며, 특정 금융투자상품의 매수·매도를 권유하거나 "
    "개별적인 투자자문을 제공하지 않습니다. 모델 수치는 가상 가정에 따른 예시입니다."
)


@dataclass
class Note:
    slug: str
    title: str
    date: dt.date
    issue: int
    tags: List[str]
    summary: str
    body: str
    model: Optional[str] = None
    meta: Dict[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return f"Vol.{self.issue} · {self.date:%Y.%m.%d} · {self.title}"


class NoteError(ValueError):
    pass


_FM = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)


def parse_note(text: str, slug: str = "note") -> Note:
    m = _FM.match(text.lstrip("﻿"))
    if not m:
        raise NoteError(f"{slug}: 파일 맨 위에 --- 로 둘러싼 front matter가 필요합니다.")
    meta: Dict[str, str] = {}
    for ln, line in enumerate(m.group(1).splitlines(), 1):
        line = line.split(" #", 1)[0].rstrip()
        if not line.strip():
            continue
        if ":" not in line:
            raise NoteError(f"{slug}: front matter {ln}번째 줄은 'key: value' 형식이어야 합니다.")
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    missing = [k for k in REQUIRED if not meta.get(k)]
    if missing:
        raise NoteError(f"{slug}: 필수 항목 누락 — {', '.join(missing)}")
    try:
        date = dt.date.fromisoformat(meta["date"])
    except ValueError as e:
        raise NoteError(f"{slug}: date는 YYYY-MM-DD 형식이어야 합니다.") from e
    try:
        issue = int(meta["issue"])
    except ValueError as e:
        raise NoteError(f"{slug}: issue는 정수여야 합니다.") from e
    tags = [t.strip() for t in meta["tags"].split(",") if t.strip()]
    return Note(slug=slug, title=meta["title"], date=date, issue=issue, tags=tags,
                summary=meta["summary"], body=m.group(2).strip(), model=meta.get("model") or None,
                meta=meta)


def load_notes(directory: Path = NOTES_DIR) -> List[Note]:
    """최신 노트가 먼저 오도록 정렬해 반환. 호 번호 중복은 오류로 처리."""
    notes = [parse_note(p.read_text(encoding="utf-8"), p.stem) for p in sorted(Path(directory).glob("*.md"))]
    seen: Dict[int, str] = {}
    for n in notes:
        if n.issue in seen:
            raise NoteError(f"호 번호 {n.issue}가 {seen[n.issue]}와 {n.slug}에 중복됩니다.")
        seen[n.issue] = n.slug
    return sorted(notes, key=lambda n: (n.date, n.issue), reverse=True)


def all_tags(notes: List[Note]) -> List[str]:
    out: List[str] = []
    for n in notes:
        for t in n.tags:
            if t not in out:
                out.append(t)
    return out


def filter_notes(notes: List[Note], tags: Optional[List[str]] = None, query: str = "") -> List[Note]:
    q = query.strip().lower()
    res = []
    for n in notes:
        if tags and not set(tags) & set(n.tags):
            continue
        if q and q not in (n.title + n.summary + n.body).lower():
            continue
        res.append(n)
    return res


def to_newsletter_markdown(note: Note, extra_sections: Optional[List[str]] = None,
                           app_url: str = "https://infra-deal-lab-bryan.streamlit.app/research_notes") -> str:
    """스티비·브런치 등에 붙여넣을 발행용 마크다운 (본문 + 모델 결과 + 고지문)."""
    parts = [f"# {note.title}", f"*Infra Deal Lab 리서치 노트 Vol.{note.issue} · {note.date:%Y.%m.%d}*",
             f"> {note.summary}", note.body]
    parts += list(extra_sections or [])
    parts += ["---", f"인터랙티브 모델과 지난 호: {app_url}", f"*{DISCLAIMER}*"]
    return "\n\n".join(parts) + "\n"
