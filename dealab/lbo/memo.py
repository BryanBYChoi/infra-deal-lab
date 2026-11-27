"""LBO 결과로 '투자심의 요약(IC Memo)' Word 문서를 자동 생성.

숫자와 표, 규칙 기반 검토 포인트는 자동으로 채우고, 심의 의견란은 작성자가 직접 씁니다.
"""
from __future__ import annotations

import io
from datetime import date
from typing import List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from .model import LBOInputs, LBOResult, irr_grid, run_lbo

FONT = "Malgun Gothic"


def _font(run, size=None, bold=None, color=None):
    run.font.name = FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def _p(doc, text, size=10.5, bold=False, color=None, align=None):
    para = doc.add_paragraph()
    _font(para.add_run(text), size, bold, color)
    if align:
        para.alignment = align
    return para


def _h(doc, text):
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(10)
    _font(para.add_run(text), 13, True, "1F3A5F")


def _table(doc, rows: List[List[str]], widths_right: bool = True):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            cell = t.cell(i, j)
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(v))
            _font(run, 9.5, bold=(i == 0))
            if j > 0 and widths_right:
                cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    return t


def _n(v, d=0):
    return f"{v:,.{d}f}"


def _pct(v):
    return "n/a" if v is None else f"{v * 100:.1f}%"


def review_points(inp: LBOInputs, res: LBOResult) -> List[str]:
    """숫자에서 자동으로 뽑는 검토 포인트."""
    pts = []
    gain = res.bridge["합계 (= 지분가치 증가)"]
    mult = res.bridge["배수 변화"]
    if gain > 0 and mult / gain > 0.3:
        pts.append(f"지분가치 증가의 {mult / gain:.0%}가 Exit 배수 확대에서 나옵니다. 배수 확대 근거(시장 비교, 성장 스토리)를 검증해야 합니다.")
    if inp.exit_multiple > inp.entry_multiple:
        pts.append("Exit 배수가 Entry 배수보다 높습니다. 보수적 시나리오(Exit = Entry 이하)의 수익률도 함께 보고하세요.")
    margin_up = inp.ebitda_margin[-1] - inp.ltm_ebitda_margin
    if margin_up > 0.015:
        pts.append(f"EBITDA 마진이 {margin_up * 100:.1f}%p 개선된다고 가정했습니다. 원가절감·가격전가 계획의 실사 근거가 필요합니다.")
    if res.returns["entry_leverage"] > 5:
        pts.append(f"인수 시 총차입/EBITDA {res.returns['entry_leverage']:.1f}배로 레버리지가 높은 편입니다. 재무약정(Covenant) 여유를 확인하세요.")
    if res.returns["min_int_cover"] < 2.5:
        pts.append(f"최저 이자보상배율이 {res.returns['min_int_cover']:.1f}배입니다. 금리 상승 시나리오를 점검하세요.")
    if res.dcf["tv_share_gordon"] > 0.7:
        pts.append(f"DCF 기업가치의 {res.dcf['tv_share_gordon']:.0%}가 잔존가치입니다. WACC·영구성장률 민감도를 함께 보세요.")
    prem = res.dcf["premium_vs_gordon"]
    if prem > 0.10:
        pts.append(f"인수 EV가 DCF(영구성장법) 대비 {prem:.0%} 높습니다. 시너지·통제권 프리미엄의 근거가 필요합니다.")
    elif prem < -0.10:
        pts.append(f"인수 EV가 DCF(영구성장법) 대비 {-prem:.0%} 낮습니다. 매도자가 수용할 가격인지, 숨은 위험(우발부채 등)은 없는지 확인하세요.")
    pts += [
        "재무실사(QoE): LTM EBITDA의 정상화 조정(일회성 손익, 특수관계자 거래) 확인",
        "순운전자본의 정상 수준(peg)과 계절성 확인 — 가격조정 조항과 연결",
        "CAPEX를 유지보수/성장으로 구분하고 감가상각비와의 차이 검토",
        "주식매매계약(SPA): 진술보장 범위·손해배상 한도, 진술보장보험(W&I) 가입 여부와 면책 항목",
        "인수금융 약정: 재무약정(레버리지·이자보상), 배당 제한, 조기상환(cash sweep) 조건",
    ]
    return pts


def build_memo(inp: LBOInputs, res: Optional[LBOResult] = None, author: str = "작성자") -> Document:
    res = res or run_lbo(inp)
    su, ret, R, H = res.sources_uses, res.returns, res.rows, inp.years
    doc = Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Pt(54)

    _p(doc, "투자심의 요약 (Investment Committee Memo)", 18, True, "1F3A5F")
    _p(doc, f"{inp.company_name} · 작성일 {date.today():%Y-%m-%d} · 작성 {author}", 10, color="666666")
    _p(doc, "※ Infra Deal Lab에서 자동 생성한 교육·참고용 예시입니다. 투자 권유나 자문이 아닙니다.", 9, color="999999")

    _h(doc, "1. 거래 개요")
    _p(doc, (f"LTM EBITDA {_n(inp.ltm_ebitda)}억원 기업을 EV/EBITDA {inp.entry_multiple:.1f}배, "
             f"인수 EV {_n(su['purchase_ev'])}억원에 인수합니다. 인수자금 {_n(su['uses_total'])}억원 중 "
             f"차입 {_n(su['senior'] + su['sub'])}억원(총차입/EBITDA {ret['entry_leverage']:.1f}배), "
             f"스폰서 출자 {_n(su['sponsor_equity'])}억원입니다. {H}년 보유 후 EV/EBITDA {inp.exit_multiple:.1f}배에 "
             f"매각한다고 가정하면 IRR {_pct(ret['irr'])}, MOIC {ret['moic']:.2f}배입니다."))

    _h(doc, "2. 핵심 지표")
    _table(doc, [
        ["지표", "값"],
        ["IRR / MOIC", f"{_pct(ret['irr'])} / {ret['moic']:.2f}x"],
        ["Exit 지분가치", f"{_n(ret['exit_equity'])} 억원"],
        ["총차입/EBITDA (인수 → 회수)", f"{ret['entry_leverage']:.2f}x → {ret['exit_leverage']:.2f}x"],
        ["최저 이자보상배율", f"{ret['min_int_cover']:.2f}x"],
        ["DCF 기업가치 (영구성장 / Exit 배수)", f"{_n(res.dcf['ev_gordon'])} / {_n(res.dcf['ev_exit'])} 억원"],
        ["인수 EV의 DCF 대비 프리미엄", _pct(res.dcf["premium_vs_gordon"])],
    ])

    _h(doc, "3. Sources & Uses (억원)")
    _table(doc, [
        ["Sources", "금액", "Uses", "금액"],
        ["선순위 대출", _n(su["senior"], 1), "인수 EV", _n(su["purchase_ev"], 1)],
        ["후순위 대출", _n(su["sub"], 1), "거래 수수료", _n(su["transaction_fee"], 1)],
        ["스폰서 출자", _n(su["sponsor_equity"], 1), "금융 수수료", _n(su["financing_fee"], 1)],
        ["", "", "재무상태표 현금", _n(su["cash_to_bs"], 1)],
        ["합계", _n(su["sources_total"], 1), "합계", _n(su["uses_total"], 1)],
    ])

    _h(doc, "4. 재무 전망 (억원)")
    head = ["항목"] + [("LTM" if t == 0 else f"{t}년차") for t in range(H + 1)]
    fin = [head]
    for key, label, fmt in [("revenue", "매출", 0), ("ebitda", "EBITDA", 0), ("margin", "EBITDA 마진", "p"),
                            ("fcf_pre_debt", "부채상환 전 현금흐름", 0), ("net_debt", "순차입금", 0),
                            ("lev_total", "총차입/EBITDA", "x")]:
        row = [label]
        for t in range(H + 1):
            v = R[key][t]
            if fmt == "p":
                row.append(_pct(v))
            elif fmt == "x":
                row.append(f"{v:.2f}x")
            else:
                row.append("–" if (t == 0 and key == "fcf_pre_debt") else _n(v))
        fin.append(row)
    _table(doc, fin)

    _h(doc, "5. 가치창출 분해 (억원)")
    gain = res.bridge["합계 (= 지분가치 증가)"]
    _table(doc, [["요인", "금액", "비중"]] + [
        [k, _n(v, 1), _pct(v / gain) if gain and not k.startswith("합계") else ("100%" if k.startswith("합계") else "")]
        for k, v in res.bridge.items()
    ])

    _h(doc, "6. 인수금융 구조")
    paid = su["senior"] - R["senior"][H]
    _p(doc, (f"선순위 {_n(su['senior'])}억원(금리 {_pct(inp.senior_rate)}, 연 {_pct(inp.senior_amort)} 의무상환, "
             f"잉여현금의 {_pct(inp.cash_sweep)} cash sweep)과 후순위 {_n(su['sub'])}억원(금리 {_pct(inp.sub_rate)}, "
             f"만기 일시상환)으로 구성했습니다. 보유기간 동안 선순위 {_n(paid)}억원"
             f"({paid / su['senior']:.0%})을 상환해 회수 시 총차입/EBITDA가 {ret['exit_leverage']:.2f}배로 낮아집니다."))

    _h(doc, "7. 민감도 — IRR (행: Entry 배수, 열: Exit 배수)")
    ent = [inp.entry_multiple + d for d in (-1.0, -0.5, 0, 0.5, 1.0)]
    ext = [inp.exit_multiple + d for d in (-1.0, -0.5, 0, 0.5, 1.0)]
    grid = irr_grid(inp, ent, ext)
    _table(doc, [["Entry \\ Exit"] + [f"{x:.1f}x" for x in ext]] +
           [[f"{e:.1f}x"] + [_pct(v) for v in row] for e, row in zip(ent, grid)])

    _h(doc, "8. 검토 포인트 (자동 생성)")
    for pt in review_points(inp, res):
        para = doc.add_paragraph(style="List Bullet")
        _font(para.add_run(pt), 10)

    _h(doc, "9. 심의 의견")
    _p(doc, "[작성자 기재: 승인 / 조건부 승인 / 반려 및 사유]", 10.5, color="1F4FBF")
    return doc


def to_docx_bytes(inp: LBOInputs, res: Optional[LBOResult] = None, author: str = "작성자") -> bytes:
    buf = io.BytesIO()
    build_memo(inp, res, author).save(buf)
    return buf.getvalue()
