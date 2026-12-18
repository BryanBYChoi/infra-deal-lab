"""인용생성기 — 리서치 노트의 '## 출처'를 학술지 각주·참고문헌 형식으로 바꾸고 점검합니다.

대상 시리즈: LNG 밸류체인 노트, 조선·해양방산 리포트 (해상풍력·ESS 노트도 함께 읽을 수 있음).

노트의 출처 한 줄은 다음 형식을 따릅니다(기존 노트와 같음).

    - 매체(원출처), 「제목」, 2026. 12. 3. (메모) <https://주소>

주소(<...>)는 선택이지만, 학술지 작성요령은 인터넷 인용에 <도메인>과 날짜를 요구하므로
없으면 '경고'로 표시합니다. 출력 형식은 「선박건조금융법정책연구」 작성요령 11항·12항을 기준으로 합니다.

    (다) 신문·잡지: 필자, “제목” 게재지(영문은 이탤릭체), 출판기관, 연도, 일자, 면수
    (마) 인터넷: 웹사이트 운영기관명, <도메인 명>, 연월일자
    12항: 국내문헌(가나다) → 외국문헌(ABC) → 인터넷 웹사이트

이탤릭은 마크다운 *...* 로 표시합니다(Streamlit·워드·한글 붙여넣기 전 확인용).
Crossref 조회 때 연락처를 보내려면 환경 변수 CROSSREF_MAILTO 를 설정합니다(선택).
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

from dealab.research.notes import Note, load_notes

ROOT = Path(__file__).resolve().parents[2]
SERIES: Dict[str, Path] = {
    "LNG 밸류체인 리서치 노트": ROOT / "research" / "lng" / "notes",
    "조선·해양방산 리서치 리포트": ROOT / "research" / "shipbuilding" / "notes",
    "해상풍력·ESS 리서치 노트": ROOT / "research" / "notes",
}
SOURCE_HEADING = "## 출처"

_HANGUL = re.compile(r"[가-힣]")
_DATE = re.compile(r"(\d{4})\.(?:\s*(\d{1,2})\.)?(?:\s*(\d{1,2})\.)?")
_URL = re.compile(r"<\s*(https?://[^>\s]+)\s*>|(https?://\S+)")
_TITLE = re.compile(r"[「“\"](.+?)[」”\"]")
_DOI = re.compile(r"\b(10\.\d{4,9}/[^\s<>]+)", re.I)

# 학술 인용에 부적합하거나 원출처 확인이 필요한 출처
WEAK_SOURCES = ("wikipedia", "위키백과", "나무위키", "blog", "블로그")
PRESS_WORDS = ("보도자료", "설명자료", "press release", "announcement")


@dataclass
class Citation:
    raw: str
    publisher: str = ""          # 매체·기관 (예: 파이낸셜뉴스, gCaptain)
    via: str = ""                # 괄호 안 원출처 (예: Bloomberg, 클락슨리서치 인용)
    title: str = ""
    year: Optional[int] = None
    month: Optional[int] = None
    day: Optional[int] = None
    url: str = ""
    doi: str = ""
    note: str = ""               # 날짜 뒤 괄호 메모
    title_quoted: bool = True    # 「」로 제목을 적었는지
    series: str = ""
    issue: Optional[int] = None
    note_date: Optional[date] = None
    slug: str = ""
    issues: List[Tuple[str, str]] = field(default_factory=list)  # (등급, 내용) 등급: 오류/경고/확인

    @property
    def domestic(self) -> bool:
        """국내 매체 여부: 매체명에 한글이 있으면 국내로 봅니다."""
        return bool(_HANGUL.search(self.publisher))

    @property
    def kind(self) -> str:
        low = (self.publisher + " " + self.title + " " + self.via + " " + self.note).lower()
        if self.doi:
            return "논문"
        if any(w in low for w in PRESS_WORDS):
            return "보도자료"
        if any(w in low for w in WEAK_SOURCES):
            return "백과·블로그"
        return "신문·인터넷"

    @property
    def date_text(self) -> str:
        if not self.year:
            return ""
        s = f"{self.year}."
        if self.month:
            s += f" {self.month}."
        if self.day:
            s += f" {self.day}."
        return s

    @property
    def domain(self) -> str:
        return urlparse(self.url).netloc if self.url else ""

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["issues"] = "; ".join(f"[{a}] {b}" for a, b in self.issues)
        d["kind"] = self.kind
        d["domestic"] = self.domestic
        d["footnote"] = footnote(self)
        return d


# ------------------------------------------------------------------ 파싱
def _split_publisher(head: str) -> Tuple[str, str]:
    """'gCaptain(Bloomberg)' → ('gCaptain', 'Bloomberg'). 괄호가 없으면 via는 빈 문자열."""
    head = head.strip().rstrip(",").strip()
    m = re.match(r"^(.*?)\s*\((.+)\)\s*$", head)
    if m and m.group(1):
        return m.group(1).strip(), m.group(2).strip()
    return head, ""


def parse_source_line(line: str) -> Citation:
    """출처 한 줄을 Citation으로. 형식이 조금 달라도 최대한 읽고, 모자란 부분은 점검에서 잡습니다."""
    text = re.sub(r"^[-*•]\s*", "", line.strip())
    c = Citation(raw=text)

    m = _URL.search(text)
    if m:
        c.url = (m.group(1) or m.group(2)).rstrip(").,")
        text = (text[: m.start()] + text[m.end():]).strip()
    m = _DOI.search(text) or _DOI.search(c.url)
    if m:
        c.doi = m.group(1).rstrip(").,")

    t = _TITLE.search(text)
    if t:
        c.title = t.group(1).strip()
        head, tail = text[: t.start()], text[t.end():]
    else:
        c.title_quoted = False
        parts = text.split(",", 1)
        head = parts[0]
        tail = parts[1] if len(parts) > 1 else ""
        dm = _DATE.search(tail)
        c.title = (tail[: dm.start()] if dm else tail).strip(" ,")
        tail = tail[dm.start():] if dm else ""
    c.publisher, c.via = _split_publisher(head)
    m = re.match(r"^(.*?)\s*(보도자료|설명자료)$", c.publisher)
    press = ""
    if m and m.group(1):
        c.publisher, press = m.group(1), m.group(2)

    d = _DATE.search(tail)
    if d:
        c.year = int(d.group(1))
        c.month = int(d.group(2)) if d.group(2) else None
        c.day = int(d.group(3)) if d.group(3) else None
        after = tail[d.end():]
    else:
        after = tail
    c.note = "; ".join([press] * bool(press) + [n.strip() for n in re.findall(r"\(([^()]*)\)", after) if n.strip()])
    return c


def source_section(body: str) -> str:
    i = body.find(SOURCE_HEADING)
    if i < 0:
        return ""
    rest = body[i + len(SOURCE_HEADING):]
    m = re.search(r"\n## ", rest)
    return rest[: m.start()] if m else rest


def citations_from_note(note: Note, series: str = "") -> List[Citation]:
    out = []
    for line in source_section(note.body).splitlines():
        if re.match(r"^\s*[-*•]\s+\S", line):
            c = parse_source_line(line)
            c.series, c.issue, c.note_date, c.slug = series, note.issue, note.date, note.slug
            out.append(c)
    return out


def collect(series_names: Optional[Iterable[str]] = None,
            dirs: Optional[Dict[str, Path]] = None) -> List[Citation]:
    """여러 시리즈의 모든 호에서 출처를 모아 점검까지 마친 목록을 돌려줍니다."""
    dirs = dirs or SERIES
    names = list(series_names) if series_names else list(dirs)
    cites: List[Citation] = []
    for name in names:
        d = dirs[name]
        if not d.exists():
            continue
        for n in load_notes(d):
            cites += citations_from_note(n, name)
    validate_all(cites)
    return cites


# ------------------------------------------------------------------ 점검
def validate(c: Citation) -> List[Tuple[str, str]]:
    iss: List[Tuple[str, str]] = []
    if not c.publisher:
        iss.append(("오류", "매체·기관명이 없습니다"))
    if not c.title:
        iss.append(("오류", "제목이 없습니다"))
    elif not c.title_quoted:
        iss.append(("경고", "제목이 「」로 표시되지 않아 기사 설명으로 보입니다 — 원 기사 제목으로 바꾸세요"))
    if not c.year:
        iss.append(("오류", "날짜가 없습니다"))
    elif not c.month:
        iss.append(("경고", "월·일이 없습니다 — 작성요령은 연월일을 요구합니다"))
    elif not c.day:
        iss.append(("경고", "일자가 없습니다 — 작성요령은 연월일을 요구합니다"))
    if c.year and c.note_date:
        try:
            if date(c.year, c.month or 1, c.day or 1) > c.note_date:
                iss.append(("오류", f"출처 날짜가 노트 발간일({c.note_date})보다 늦습니다"))
        except ValueError:
            iss.append(("오류", "날짜 형식이 잘못되었습니다"))
    if not c.url:
        iss.append(("경고", "주소(<https://...>)가 없습니다 — 인터넷 인용은 <도메인>이 필요합니다"))
    elif not urlparse(c.url).netloc:
        iss.append(("오류", "주소 형식이 잘못되었습니다"))
    if c.kind == "백과·블로그":
        iss.append(("경고", "백과사전·블로그는 학술 인용에 부적합합니다 — 원자료로 바꾸세요"))
    if is_secondary(c):
        iss.append(("확인", f"2차 인용입니다 — 가능하면 원출처({c.via or c.note})를 직접 인용하세요"))
    return iss


def is_secondary(c: Citation) -> bool:
    """2차 인용 여부. '서울경제(Seoul Economic Daily)'처럼 괄호가 매체의 영문명일 뿐이면 2차 인용이 아닙니다."""
    if "인용" in c.via or "인용" in c.note:
        return True
    if not c.via or c.kind == "보도자료":
        return False
    return not (c.domestic and not _HANGUL.search(c.via))


def _key(c: Citation) -> str:
    return re.sub(r"\W+", "", (c.title or c.raw).lower())


def validate_all(cites: List[Citation]) -> None:
    """개별 점검 + 같은 호 안의 중복. 여러 호에 같은 기사가 나오는 것은 정상이므로 따로 표시하지 않습니다."""
    seen: Dict[Tuple[str, str, Optional[int]], int] = {}
    for c in cites:
        c.issues = validate(c)
        k = (c.series, _key(c), c.issue)
        seen[k] = seen.get(k, 0) + 1
    for c in cites:
        if seen[(c.series, _key(c), c.issue)] > 1:
            c.issues.append(("경고", "같은 호에 같은 출처가 두 번 있습니다"))


def summary(cites: List[Citation]) -> Dict[str, int]:
    out = {"전체": len(cites), "오류": 0, "경고": 0, "확인": 0, "주소 없음": 0}
    for c in cites:
        for lvl, _ in c.issues:
            out[lvl] += 1
        if not c.url:
            out["주소 없음"] += 1
    return out


# ------------------------------------------------------------------ 형식
def _pub(c: Citation) -> str:
    name = c.publisher if c.domestic else f"*{c.publisher}*"
    if c.kind == "보도자료" and c.via:
        name += f"({c.via})"
    return name


def footnote(c: Citation, page: str = "") -> str:
    """작성요령 11항 (다)·(마) 형식의 각주 1개. 영문 게재지는 이탤릭(*...*)."""
    parts = [f"{_pub(c)}, “{c.title}”"]
    if c.url:
        parts.append(f"<{c.url}>")
    if c.date_text:
        parts.append(c.date_text.rstrip("."))
    s = ", ".join(parts)
    if page:
        s += f", {page}"
    return s + "."


def bibliography(cites: List[Citation]) -> str:
    """12항: 국내(가나다) → 외국(ABC). 리서치 노트 출처는 모두 '인터넷 웹사이트' 묶음에 들어갑니다.
    같은 기사는 한 번만 싣습니다."""
    uniq: Dict[str, Citation] = {}
    for c in cites:
        uniq.setdefault(_key(c), c)
    dom = sorted([c for c in uniq.values() if c.domestic], key=lambda c: (c.publisher, c.title))
    forn = sorted([c for c in uniq.values() if not c.domestic], key=lambda c: (c.publisher.lower(), c.title.lower()))
    lines = ["## 참고문헌", "", "### 인터넷 웹사이트", "", "**국내**", ""]
    lines += [f"- {footnote(c)}" for c in dom]
    lines += ["", "**외국**", ""]
    lines += [f"- {footnote(c)}" for c in forn]
    return "\n".join(lines) + "\n"


def footnote_list(cites: List[Citation]) -> str:
    """각주 번호를 붙인 목록. 같은 기사를 다시 인용하면 '앞의 글(주 n)'로 줄입니다."""
    first: Dict[str, int] = {}
    lines = []
    for i, c in enumerate(cites, 1):
        k = _key(c)
        if k in first:
            lines.append(f"{i}) {_pub(c)}, 앞의 글(주 {first[k]}).")
        else:
            first[k] = i
            lines.append(f"{i}) {footnote(c)}")
    return "\n".join(lines) + "\n"


def to_csv(cites: List[Citation]) -> str:
    cols = ["series", "issue", "publisher", "via", "title", "year", "month", "day", "url", "kind",
            "domestic", "footnote", "issues", "raw"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for c in cites:
        w.writerow(c.to_dict())
    return buf.getvalue()


def note_source_line(c: Citation) -> str:
    """노트에 다시 붙여 넣을 수 있는 정리된 출처 줄 (노트 형식 유지 + 주소)."""
    s = f"- {c.publisher}{f'({c.via})' if c.via else ''}, 「{c.title}」"
    if c.date_text:
        s += f", {c.date_text}"
    if c.note and c.note != c.via:
        s += f" ({c.note})"
    if c.url:
        s += f" <{c.url}>"
    return s


# ------------------------------------------------------------------ 외부 조회 (선택)
Fetcher = Callable[[str], bytes]


def _http_get(url: str, timeout: float = 10.0) -> bytes:
    agent = "infra-deal-lab/1.0"
    mailto = os.environ.get("CROSSREF_MAILTO")
    if mailto:
        agent += f" (mailto:{mailto})"
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (https 주소만 사용)
        return r.read()


def crossref_lookup(doi: str, fetch: Fetcher = _http_get) -> Citation:
    """DOI로 Crossref 서지를 가져옵니다. 결과는 article_footnote()로 서양 논문 형식이 됩니다."""
    data = json.loads(fetch(f"https://api.crossref.org/works/{doi}"))["message"]
    authors = data.get("author", [])
    names = ", ".join(" ".join(x for x in (a.get("given"), a.get("family")) if x) for a in authors[:3])
    if len(authors) > 3:
        names += " et al."
    parts = (data.get("issued", {}).get("date-parts") or [[None]])[0]
    c = Citation(raw=f"doi:{doi}", publisher=names or (data.get("publisher") or ""),
                 title=(data.get("title") or [""])[0], doi=doi, url=f"https://doi.org/{doi}")
    c.year = parts[0] if parts else None
    c.month = parts[1] if len(parts) > 1 else None
    c.day = parts[2] if len(parts) > 2 else None
    c.via = (data.get("container-title") or [""])[0]
    c.note = ", ".join(x for x in (f"Vol. {data['volume']}" if data.get("volume") else "",
                                   f"No. {data['issue']}" if data.get("issue") else "") if x)
    if data.get("page"):
        c.note += (", " if c.note else "") + f"pp. {data['page']}"
    return c


def article_footnote(c: Citation, page: str = "") -> str:
    """작성요령 (나) 2) 서양서 논문: 필자, “논문명” 게재지명(이탤릭체), 호수, 연도, 면수."""
    s = f"{c.publisher}, “{c.title}” *{c.via}*"
    if c.note:
        s += f", {c.note}"
    if c.year:
        s += f", {c.year}"
    if page:
        s += f", p. {page}"
    return s + "."


def check_url(url: str, timeout: float = 8.0) -> Tuple[bool, str]:
    """주소가 열리는지 확인합니다(HEAD, 안 되면 GET). 연결이 안 되면 False와 사유를 돌려줍니다."""
    last = ""
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "Mozilla/5.0 infra-deal-lab"})
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
                return (200 <= r.status < 400), str(r.status)
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405):
                last = str(e.code)
                continue
            return False, str(e.code)
        except Exception as e:  # 연결 실패·시간 초과
            last = type(e).__name__
    return False, last
