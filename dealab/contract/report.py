"""계약 검토 결과(규칙 기반 또는 LLM)를 Word 보고서로."""
from __future__ import annotations

import io
from datetime import date
from typing import Any, Dict

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from .schema import RISK_LABEL

FONT = "Malgun Gothic"


def _run(par, text, size=10, bold=False, color=None):
    r = par.add_run(text)
    r.font.name = FONT
    r._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    r.font.size = Pt(size)
    r.bold = bold
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    return r


def _p(doc, text, size=10, bold=False, color=None, style=None):
    par = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    _run(par, text, size, bold, color)
    return par


def build_report(result: Dict[str, Any], title: str = "투자계약 검토 보고서") -> Document:
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Pt(54)
    engine = "Claude LLM 검토" if result.get("engine") == "llm" else "규칙 기반 1차 검토"
    _p(doc, title, 18, True, "1F3A5F")
    meta = result.get("meta", {})
    _p(doc, f"{date.today():%Y-%m-%d} · {engine}" + (f" · {meta.get('model')}" if meta.get("model") else ""), 10, color="666666")
    _p(doc, "※ Infra Deal Lab 자동 생성 검토 보조 자료입니다. 법률 자문이 아니며, 최종 판단은 변호사 검토를 거쳐야 합니다.", 9, color="999999")

    if result.get("overall_summary"):
        _p(doc, "종합 의견", 13, True, "1F3A5F")
        _p(doc, result["overall_summary"])
        if result.get("buyer_friendliness"):
            _p(doc, f"매수인 우호도: {result['buyer_friendliness']} / 5 (1 = 매도인에 매우 유리)", 10, True)

    rc = result.get("risk_counts", {})
    _p(doc, "위험도 요약", 13, True, "1F3A5F")
    _p(doc, f"{RISK_LABEL['high']} {rc.get('high', 0)}건 · {RISK_LABEL['medium']} {rc.get('medium', 0)}건 · "
            f"{RISK_LABEL['low']} {rc.get('low', 0)}건 · {RISK_LABEL['none']} {rc.get('none', 0)}건")

    for key, head in (("top_risks", "핵심 위험"), ("negotiation_points", "협상 포인트")):
        if result.get(key):
            _p(doc, head, 13, True, "1F3A5F")
            for x in result[key]:
                _p(doc, x, style="List Bullet")

    _p(doc, "조항별 검토", 13, True, "1F3A5F")
    t = doc.add_table(rows=1, cols=4)
    t.style = "Light Grid Accent 1"
    for i, h in enumerate(["항목", "조항", "위험도", "검토 내용 · 협상 제안"]):
        t.rows[0].cells[i].text = ""
        _run(t.rows[0].cells[i].paragraphs[0], h, 9.5, True)
    for c in result.get("clauses", []):
        row = t.add_row().cells
        body = c.get("summary", "")
        if c.get("risk_reason"):
            body += f"\n· 이유: {c['risk_reason']}"
        if c.get("recommendation"):
            body += f"\n· 제안: {c['recommendation']}"
        for i, v in enumerate([c.get("label", c["category"]), c.get("section_ref") or ("없음" if not c.get("found") else ""),
                               RISK_LABEL.get(c.get("risk_level", "none"), ""), body]):
            row[i].text = ""
            _run(row[i].paragraphs[0], v, 9)

    missing = result.get("missing_rw_topics")
    if missing:
        _p(doc, "진술보장 누락 의심 주제", 13, True, "1F3A5F")
        _p(doc, ", ".join(missing))
    wi = result.get("wi_insurance")
    if wi:
        _p(doc, "진술보장보험(W&I) 관점", 13, True, "1F3A5F")
        if wi.get("summary"):
            _p(doc, wi["summary"])
        for g in wi.get("gaps", []):
            _p(doc, g, style="List Bullet")
    return doc


def to_docx_bytes(result: Dict[str, Any], title: str = "투자계약 검토 보고서") -> bytes:
    buf = io.BytesIO()
    build_report(result, title).save(buf)
    return buf.getvalue()
