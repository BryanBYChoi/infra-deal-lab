"""LBO·3-Statement·DCF 모델을 수식 기반 Excel로 내보내기.

이자는 기초잔액 기준이라 순환참조가 없으므로, 부채 상환(의무상환·cash sweep)까지
전부 Excel 수식으로 연결됩니다. 연도별 매출성장률·EBITDA 마진은 Model 시트의
파란 글씨 칸에서 바로 바꿀 수 있습니다.
"""
from __future__ import annotations

import io
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

from .model import LBOInputs, LBOResult, dcf_grid, irr_grid, run_lbo

BLUE = Font(color="1F4FBF")
BOLD = Font(bold=True)
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
SECTION_FILL = PatternFill("solid", fgColor="E8EEF6")
KPI_FILL = PatternFill("solid", fgColor="FFF7E0")
THIN = Side(style="thin", color="BFC7D5")
NUM = '#,##0.0;[Red](#,##0.0);"-"'
PCT = '0.0%'
X = '0.00"x"'

INPUTS = [
    ("영업", "ltm_revenue", "LTM 매출", "억원", NUM),
    ("영업", "ltm_ebitda_margin", "LTM EBITDA 마진", "%", PCT),
    ("영업", "da_pct_revenue", "감가상각비 / 매출", "%", PCT),
    ("영업", "capex_pct_revenue", "CAPEX / 매출", "%", PCT),
    ("영업", "nwc_pct_revenue", "순운전자본 / 매출", "%", PCT),
    ("영업", "opening_ppe", "인수 시점 유형자산", "억원", NUM),
    ("영업", "tax_rate", "법인세율", "%", PCT),
    ("거래", "entry_multiple", "Entry EV/EBITDA", "x", X),
    ("거래", "exit_multiple", "Exit EV/EBITDA", "x", X),
    ("거래", "transaction_fee_pct", "거래 수수료 (EV 대비)", "%", PCT),
    ("거래", "financing_fee_pct", "금융 수수료 (차입금 대비)", "%", PCT),
    ("거래", "min_cash", "최소 보유현금", "억원", NUM),
    ("인수금융", "senior_multiple", "선순위 대출 / LTM EBITDA", "x", X),
    ("인수금융", "senior_rate", "선순위 금리", "%", PCT),
    ("인수금융", "senior_amort", "선순위 연간 의무상환 (최초 원금 대비)", "%", PCT),
    ("인수금융", "cash_sweep", "Cash sweep 비율", "%", PCT),
    ("인수금융", "sub_multiple", "후순위 대출 / LTM EBITDA (만기 일시상환)", "x", X),
    ("인수금융", "sub_rate", "후순위 금리", "%", PCT),
    ("DCF", "wacc", "WACC", "%", PCT),
    ("DCF", "terminal_growth", "영구성장률", "%", PCT),
]
DERIVED = [
    ("ltm_ebitda", "LTM EBITDA", "=ltm_revenue*ltm_ebitda_margin"),
    ("entry_ev", "인수 EV", "=entry_multiple*ltm_ebitda"),
    ("senior0", "선순위 대출", "=senior_multiple*ltm_ebitda"),
    ("sub0", "후순위 대출", "=sub_multiple*ltm_ebitda"),
    ("txn_fee", "거래 수수료", "=entry_ev*transaction_fee_pct"),
    ("fin_fee", "금융 수수료", "=(senior0+sub0)*financing_fee_pct"),
    ("uses_total", "인수자금 총액 (Uses)", "=entry_ev+txn_fee+fin_fee+min_cash"),
    ("sponsor_equity", "스폰서 출자", "=uses_total-senior0-sub0"),
]


def _name(wb, name, ref):
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def _section(ws, r, text, ncols):
    ws.cell(r, 1, text).font = BOLD
    for c in range(1, ncols + 1):
        ws.cell(r, c).fill = SECTION_FILL


def build_workbook(inp: LBOInputs, result: Optional[LBOResult] = None) -> Workbook:
    res = result or run_lbo(inp)
    H = inp.years
    wb = Workbook()

    # ---------------------------------------------------------------- Inputs
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = f"{inp.company_name} — LBO 가정"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "파란 글씨 = 입력값, 검은 글씨 = 수식. 단위: 억원. 연도별 성장률·마진은 Model 시트에서 입력."
    ws["A2"].font = Font(italic=True, color="666666")
    r, sec = 4, None
    for s, key, label, unit, fmt in INPUTS:
        if s != sec:
            _section(ws, r, s, 4)
            r, sec = r + 1, s
        ws.cell(r, 1, label)
        c = ws.cell(r, 3, getattr(inp, key))
        c.font, c.number_format = BLUE, fmt
        ws.cell(r, 4, unit).font = Font(color="666666")
        _name(wb, key, f"Inputs!$C${r}")
        r += 1
    r += 1
    _section(ws, r, "파생값", 4)
    r += 1
    for key, label, f in DERIVED:
        ws.cell(r, 1, label)
        ws.cell(r, 3, f).number_format = NUM
        ws.cell(r, 4, "억원").font = Font(color="666666")
        _name(wb, key, f"Inputs!$C${r}")
        r += 1
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["C"].width = 14

    # ----------------------------------------------------------------- Model
    md = wb.create_sheet("Model")
    cols = [get_column_letter(4 + t) for t in range(H + 1)]
    D0, L = cols[0], cols[-1]
    md["A1"] = "3-Statement · 부채 스케줄 (단위: 억원)"
    md["A1"].font = Font(bold=True, size=14)
    layout = [
        ("year", "연차 (0 = 인수 종결/LTM)", "h"),
        ("_a", "■ 가정 (파란 글씨 입력)", None),
        ("growth", "매출 성장률", PCT), ("margin", "EBITDA 마진", PCT),
        ("_is", "■ 손익계산서", None),
        ("revenue", "매출", NUM), ("ebitda", "EBITDA", NUM), ("da", "감가상각비", NUM),
        ("ebit", "EBIT", NUM), ("int_senior", "선순위 이자 (기초잔액 기준)", NUM),
        ("int_sub", "후순위 이자", NUM), ("interest", "이자비용 합계", NUM),
        ("ebt", "법인세차감전이익", NUM), ("tax", "법인세", NUM), ("ni", "당기순이익", NUM),
        ("_cf", "■ 현금흐름표", None),
        ("nwc", "순운전자본", NUM), ("d_nwc", "순운전자본 증가", NUM), ("capex", "CAPEX", NUM),
        ("cfo", "영업활동현금흐름 (NI + D&A − ΔNWC)", NUM), ("cfi", "투자활동현금흐름", NUM),
        ("fcf", "부채상환 전 현금흐름", NUM), ("mand", "선순위 의무상환", NUM),
        ("avail", "Sweep 가능 현금 (최소현금 초과분)", NUM), ("sweep", "Cash sweep 조기상환", NUM),
        ("_bs", "■ 재무상태표", None),
        ("cash", "현금", NUM), ("nwc_bs", "순운전자본", NUM), ("ppe", "유형자산", NUM),
        ("goodwill", "영업권", NUM), ("ta", "자산 총계", NUM),
        ("senior", "선순위 대출", NUM), ("sub", "후순위 대출", NUM), ("debt", "차입금 합계", NUM),
        ("equity", "자본", NUM), ("tle", "부채·자본 총계", NUM), ("check", "대차 검증 (0이어야 정상)", NUM),
        ("_cr", "■ 신용지표", None),
        ("net_debt", "순차입금", NUM), ("lev", "총차입금 / EBITDA", X), ("lev_s", "선순위 / EBITDA", X),
        ("cover", "이자보상배율 (EBITDA / 이자)", X),
        ("_v", "■ 가치평가용", None),
        ("ufcf", "무차입 FCF (EBIT×(1−t) + D&A − CAPEX − ΔNWC)", NUM),
        ("eqflow", "스폰서 현금흐름 (출자 → 회수)", NUM),
    ]
    R, row = {}, 3
    for key, label, fmt in layout:
        R[key] = row
        md.cell(row, 1, label)
        if fmt is None:
            _section(md, row, label, 3 + H + 1)
        row += 1

    for t, c in enumerate(cols):
        p = cols[t - 1] if t else None
        A = lambda k: f"{c}{R[k]}"          # noqa: E731
        P = lambda k: f"{p}{R[k]}"          # noqa: E731
        md[A("year")] = t
        if t == 0:
            md[A("growth")] = None
            md[A("margin")] = "=ltm_ebitda_margin"
            md[A("revenue")] = "=ltm_revenue"
            md[A("ebitda")] = f"={A('revenue')}*{A('margin')}"
            md[A("nwc")] = f"={A('revenue')}*nwc_pct_revenue"
            md[A("cash")] = "=min_cash"
            md[A("ppe")] = "=opening_ppe"
            md[A("goodwill")] = f"=entry_ev-{A('nwc')}-opening_ppe"
            md[A("senior")] = "=senior0"
            md[A("sub")] = "=sub0"
            md[A("equity")] = "=sponsor_equity-txn_fee-fin_fee"
            md[A("eqflow")] = "=-sponsor_equity"
        else:
            g = md[A("growth")]
            g.value, g.font = inp.revenue_growth[t - 1], BLUE
            m = md[A("margin")]
            m.value, m.font = inp.ebitda_margin[t - 1], BLUE
            md[A("revenue")] = f"={P('revenue')}*(1+{A('growth')})"
            md[A("ebitda")] = f"={A('revenue')}*{A('margin')}"
            md[A("da")] = f"={A('revenue')}*da_pct_revenue"
            md[A("ebit")] = f"={A('ebitda')}-{A('da')}"
            md[A("int_senior")] = f"={P('senior')}*senior_rate"
            md[A("int_sub")] = f"={P('sub')}*sub_rate"
            md[A("interest")] = f"={A('int_senior')}+{A('int_sub')}"
            md[A("ebt")] = f"={A('ebit')}-{A('interest')}"
            md[A("tax")] = f"=MAX(0,{A('ebt')})*tax_rate"
            md[A("ni")] = f"={A('ebt')}-{A('tax')}"
            md[A("nwc")] = f"={A('revenue')}*nwc_pct_revenue"
            md[A("d_nwc")] = f"={A('nwc')}-{P('nwc')}"
            md[A("capex")] = f"={A('revenue')}*capex_pct_revenue"
            md[A("cfo")] = f"={A('ni')}+{A('da')}-{A('d_nwc')}"
            md[A("cfi")] = f"=-{A('capex')}"
            md[A("fcf")] = f"={A('cfo')}+{A('cfi')}"
            md[A("mand")] = f"=MIN({P('senior')},senior0*senior_amort)"
            md[A("avail")] = f"={P('cash')}+{A('fcf')}-{A('mand')}-min_cash"
            md[A("sweep")] = f"=MAX(0,MIN({A('avail')}*cash_sweep,{P('senior')}-{A('mand')}))"
            md[A("cash")] = f"={P('cash')}+{A('fcf')}-{A('mand')}-{A('sweep')}"
            md[A("ppe")] = f"={P('ppe')}+{A('capex')}-{A('da')}"
            md[A("goodwill")] = f"={P('goodwill')}"
            md[A("senior")] = f"={P('senior')}-{A('mand')}-{A('sweep')}"
            md[A("sub")] = f"={P('sub')}"
            md[A("equity")] = f"={P('equity')}+{A('ni')}"
            md[A("cover")] = f"=IF({A('interest')}>0,{A('ebitda')}/{A('interest')},0)"
            md[A("ufcf")] = f"={A('ebit')}*(1-tax_rate)+{A('da')}-{A('capex')}-{A('d_nwc')}"
            md[A("eqflow")] = 0  # 마지막 해는 아래에서 Exit 지분가치로 연결
        md[A("nwc_bs")] = f"={A('nwc')}"
        md[A("ta")] = f"={A('cash')}+{A('nwc_bs')}+{A('ppe')}+{A('goodwill')}"
        md[A("debt")] = f"={A('senior')}+{A('sub')}"
        md[A("tle")] = f"={A('debt')}+{A('equity')}"
        md[A("check")] = f"=ROUND({A('ta')}-{A('tle')},6)"
        md[A("net_debt")] = f"={A('debt')}-{A('cash')}"
        md[A("lev")] = f"={A('debt')}/{A('ebitda')}"
        md[A("lev_s")] = f"={A('senior')}/{A('ebitda')}"
        for key, _, fmt in layout:
            if fmt and fmt != "h":
                md[f"{c}{R[key]}"].number_format = fmt
                md[f"{c}{R[key]}"].alignment = Alignment(horizontal="right")
        md[A("year")].font, md[A("year")].fill = HEAD, HEAD_FILL
        md.column_dimensions[c].width = 11
    for key in ("ebitda", "ni", "fcf", "ta", "tle"):
        for ci in range(1, 4 + H + 1):
            md.cell(R[key], ci).font = BOLD
            md.cell(R[key], ci).border = Border(top=THIN)
    md.column_dimensions["A"].width = 44
    md.column_dimensions["B"].width = 2
    md.column_dimensions["C"].width = 2
    md.freeze_panes = f"{D0}4"
    E1 = cols[1]

    def rng(k, a=D0, b=L):
        return f"Model!${a}${R[k]}:${b}${R[k]}"

    # --------------------------------------------------------------- Summary
    sm = wb.create_sheet("Summary", 0)
    sm["A1"] = f"{inp.company_name} — LBO 요약"
    sm["A1"].font = Font(bold=True, size=14)
    sm["A2"] = "모든 값은 Model·Inputs 시트를 참조하는 수식입니다. 단위: 억원 · 교육·참고용 예시"
    sm["A2"].font = Font(italic=True, color="666666")
    blocks = [
        ("Sources & Uses", [
            ("선순위 대출", "=senior0", NUM), ("후순위 대출", "=sub0", NUM),
            ("스폰서 출자", "=sponsor_equity", NUM), ("Sources 합계", "=senior0+sub0+sponsor_equity", NUM),
            ("인수 EV (cash-free debt-free)", "=entry_ev", NUM), ("거래 수수료", "=txn_fee", NUM),
            ("금융 수수료", "=fin_fee", NUM), ("재무상태표 현금", "=min_cash", NUM),
            ("Uses 합계", "=uses_total", NUM),
        ]),
        ("회수 · 수익률", [
            (f"Exit EBITDA ({H}년차)", f"=Model!{L}{R['ebitda']}", NUM),
            ("Exit EV", f"=exit_multiple*Model!{L}{R['ebitda']}", NUM),
            ("Exit 순차입금", f"=Model!{L}{R['net_debt']}", NUM),
            ("Exit 지분가치", None, NUM),
            ("IRR", f"=IRR({rng('eqflow')})", PCT),
            ("MOIC", None, X),
        ]),
        ("가치창출 분해", [
            ("EBITDA 성장", f"=entry_multiple*(Model!{L}{R['ebitda']}-ltm_ebitda)", NUM),
            ("배수 변화", f"=(exit_multiple-entry_multiple)*Model!{L}{R['ebitda']}", NUM),
            ("순차입금 감소", f"=(senior0+sub0-min_cash)-Model!{L}{R['net_debt']}", NUM),
            ("거래·금융 수수료", "=-(txn_fee+fin_fee)", NUM),
        ]),
        ("신용지표", [
            ("인수 시 총차입/EBITDA", f"=Model!{D0}{R['lev']}", X),
            ("회수 시 총차입/EBITDA", f"=Model!{L}{R['lev']}", X),
            ("최저 이자보상배율", f"=MIN({rng('cover', E1)})", X),
            ("대차 검증 최대 오차", f"=MAX({rng('check')})-MIN({rng('check')})", NUM),
        ]),
        ("DCF 교차검증 (0년차 기준)", [
            ("무차입 FCF 현재가치", f"=NPV(wacc,{rng('ufcf', E1)})", NUM),
            ("잔존가치 (영구성장)", f"=Model!{L}{R['ufcf']}*(1+terminal_growth)/(wacc-terminal_growth)", NUM),
            ("기업가치 (영구성장법)", None, NUM),
            ("기업가치 (Exit 배수법)", None, NUM),
            ("인수 EV의 DCF 대비 프리미엄", None, PCT),
        ]),
    ]
    rr, refs = 4, {}
    for title, items in blocks:
        sm.cell(rr, 1, title).font = HEAD
        sm.cell(rr, 1).fill = sm.cell(rr, 2).fill = HEAD_FILL
        rr += 1
        for label, f, fmt in items:
            sm.cell(rr, 1, label)
            refs[label] = f"B{rr}"
            c = sm.cell(rr, 2, f)
            c.number_format, c.fill = fmt, KPI_FILL
            rr += 1
        rr += 1
    sm[refs["Exit 지분가치"]] = f"={refs['Exit EV']}-{refs['Exit 순차입금']}"
    sm[refs["MOIC"]] = f"={refs['Exit 지분가치']}/sponsor_equity"
    sm[refs["기업가치 (영구성장법)"]] = (f"={refs['무차입 FCF 현재가치']}+{refs['잔존가치 (영구성장)']}"
                                    f"/(1+wacc)^{H}")
    sm[refs["기업가치 (Exit 배수법)"]] = (f"={refs['무차입 FCF 현재가치']}+exit_multiple*Model!{L}{R['ebitda']}"
                                     f"/(1+wacc)^{H}")
    sm[refs["인수 EV의 DCF 대비 프리미엄"]] = f"=entry_ev/{refs['기업가치 (영구성장법)']}-1"
    _name(wb, "exit_equity_ref", f"Summary!${refs['Exit 지분가치'][0]}${refs['Exit 지분가치'][1:]}")
    md[f"{L}{R['eqflow']}"] = "=exit_equity_ref"
    sm.column_dimensions["A"].width = 36
    sm.column_dimensions["B"].width = 16

    # ----------------------------------------------------------- Sensitivity
    se = wb.create_sheet("Sensitivity")
    se["A1"] = "민감도 (Python 계산값)"
    se["A1"].font = Font(bold=True, size=14)
    ent = [inp.entry_multiple + d for d in (-1.0, -0.5, 0, 0.5, 1.0)]
    ext = [inp.exit_multiple + d for d in (-1.0, -0.5, 0, 0.5, 1.0)]
    se["A3"] = "IRR — 행: Entry 배수, 열: Exit 배수"
    se["A3"].font = BOLD
    for j, x in enumerate(ext):
        se.cell(4, 2 + j, x).number_format = X
        se.cell(4, 2 + j).font = BOLD
    for i, (e, row) in enumerate(zip(ent, irr_grid(inp, ent, ext))):
        se.cell(5 + i, 1, e).number_format = X
        se.cell(5 + i, 1).font = BOLD
        for j, v in enumerate(row):
            se.cell(5 + i, 2 + j, v).number_format = PCT
    ws_ = [inp.wacc + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    gs_ = [inp.terminal_growth + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    se["A12"] = "DCF 기업가치(영구성장법) — 행: WACC, 열: 영구성장률"
    se["A12"].font = BOLD
    for j, g in enumerate(gs_):
        se.cell(13, 2 + j, g).number_format = PCT
        se.cell(13, 2 + j).font = BOLD
    for i, (w, row) in enumerate(zip(ws_, dcf_grid(inp, ws_, gs_))):
        se.cell(14 + i, 1, w).number_format = PCT
        se.cell(14 + i, 1).font = BOLD
        for j, v in enumerate(row):
            se.cell(14 + i, 2 + j, v).number_format = NUM
    se.column_dimensions["A"].width = 12
    return wb


def to_excel_bytes(inp: LBOInputs, result: Optional[LBOResult] = None) -> bytes:
    buf = io.BytesIO()
    build_workbook(inp, result).save(buf)
    return buf.getvalue()
