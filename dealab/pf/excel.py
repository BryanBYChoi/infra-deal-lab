"""PF 모델을 '수식이 살아 있는' Excel 파일로 내보내기.

- Inputs 시트: 모든 가정값(파란 글씨 = 직접 입력값). 이름 정의(Named range)로 수식에서 참조
- CashFlow 시트: 발전량 → 매출 → EBITDA → 세금 → CFADS → 부채 → 배당가능현금 전부 Excel 수식
- Summary 시트: IRR·DSCR·LLCR·LCOE 등 KPI도 Excel 수식(=IRR, =NPV, =MIN …)
- Sensitivity 시트: Python에서 부채를 재산정해 계산한 민감도 결과(값)

원금 상환액(sculpted principal)과 부채 규모는 실무 모델의 'copy-paste 매크로'처럼
Python에서 순환참조를 수렴시킨 결과를 값으로 넣습니다(파란 글씨). 가정을 바꾼 뒤에는
웹앱에서 다시 내려받아야 부채가 재산정됩니다.
"""
from __future__ import annotations

import io
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

from .model import PFInputs, PFResult, run_model, sensitivity

BLUE = Font(color="1F4FBF")              # 직접 입력값
BOLD = Font(bold=True)
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
SECTION_FILL = PatternFill("solid", fgColor="E8EEF6")
KPI_FILL = PatternFill("solid", fgColor="FFF7E0")
THIN = Side(style="thin", color="BFC7D5")

NUM = '#,##0;[Red](#,##0);"-"'
NUM1 = '#,##0.0;[Red](#,##0.0);"-"'
PCT = '0.00%'
X = '0.00"x"'

INPUT_SPEC = [
    # (section, key, label, unit, fmt)
    ("프로젝트", "capacity_mw", "설비용량", "MW", NUM1),
    ("프로젝트", "construction_start_year", "착공연도", "년", "0"),
    ("프로젝트", "construction_years", "건설기간 (구조값 — 변경 시 웹앱에서 재생성)", "년", "0"),
    ("프로젝트", "operation_years", "운영기간 (구조값 — 변경 시 웹앱에서 재생성)", "년", "0"),
    ("발전", "capacity_factor", "설비이용률", "%", PCT),
    ("발전", "availability", "가용률", "%", PCT),
    ("발전", "degradation", "연간 성능저하율", "%", PCT),
    ("수익", "contract_price", "고정가격계약 단가 (SMP+REC)", "원/kWh", NUM1),
    ("수익", "contract_years", "고정가격계약 기간", "년", "0"),
    ("수익", "contract_escalation", "계약단가 연간 상승률", "%", PCT),
    ("수익", "merchant_price", "계약 종료 후 시장가격 (운영 1년차 기준)", "원/kWh", NUM1),
    ("수익", "merchant_escalation", "시장가격 연간 상승률", "%", PCT),
    ("비용", "capex_per_mw", "MW당 CAPEX (개발비·건설이자 포함)", "억원/MW", NUM1),
    ("비용", "opex_per_mw", "MW당 연간 OPEX", "억원/MW/년", '0.00'),
    ("비용", "opex_escalation", "OPEX·보험료 연간 상승률", "%", PCT),
    ("비용", "insurance_rate", "연간 보험료율 (CAPEX 대비)", "%", PCT),
    ("세무", "tax_rate", "법인세율", "%", PCT),
    ("세무", "depreciation_years", "감가상각 기간 (정액법)", "년", "0"),
    ("금융", "interest_rate", "대출 All-in 금리", "%", PCT),
    ("금융", "debt_tenor", "대출 상환기간 (운영 개시 후)", "년", "0"),
    ("금융", "target_dscr", "목표 DSCR", "x", X),
    ("금융", "max_gearing", "최대 차입비율 (부채/CAPEX)", "%", PCT),
    ("평가", "discount_rate", "LCOE 할인율", "%", PCT),
    ("평가", "cost_of_equity", "자기자본비용 (Equity NPV)", "%", PCT),
]


def _name(wb: Workbook, name: str, ref: str) -> None:
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def build_workbook(inp: PFInputs, result: Optional[PFResult] = None) -> Workbook:
    res = result or run_model(inp)
    C, N = inp.construction_years, inp.periods
    wb = Workbook()

    # ------------------------------------------------------------------ Inputs
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = f"{inp.project_name} — 가정(Inputs)"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "파란 글씨 = 직접 입력값, 검은 글씨 = 수식. 단위: 억원. 교육·참고용 예시이며 투자 권유가 아닙니다."
    ws["A2"].font = Font(italic=True, color="666666")
    r = 4
    section = None
    for sec, key, label, unit, fmt in INPUT_SPEC:
        if sec != section:
            ws.cell(r, 1, sec).font = BOLD
            for c in range(1, 4):
                ws.cell(r, c).fill = SECTION_FILL
            r += 1
            section = sec
        ws.cell(r, 1, label)
        cell = ws.cell(r, 3, getattr(inp, key))
        cell.font, cell.number_format = BLUE, fmt
        ws.cell(r, 4, unit).font = Font(color="666666")
        _name(wb, key, f"Inputs!$C${r}")
        r += 1

    ws.cell(r, 1, "CAPEX 집행비율").font = BOLD
    for c in range(1, 4):
        ws.cell(r, c).fill = SECTION_FILL
    r += 1
    phase_cells = []
    for i, p in enumerate(inp.capex_phasing):
        ws.cell(r, 1, f"건설 {i + 1}년차 ({inp.construction_start_year + i})")
        cell = ws.cell(r, 3, p)
        cell.font, cell.number_format = BLUE, PCT
        phase_cells.append(f"Inputs!$C${r}")
        r += 1

    r += 1
    ws.cell(r, 1, "파생값 · 부채 규모").font = BOLD
    for c in range(1, 4):
        ws.cell(r, c).fill = SECTION_FILL
    r += 1
    ws.cell(r, 1, "총 CAPEX")
    ws.cell(r, 3, "=capacity_mw*capex_per_mw").number_format = NUM
    ws.cell(r, 4, "억원")
    _name(wb, "capex_total", f"Inputs!$C${r}")
    r += 1
    ws.cell(r, 1, f"선순위 대출 규모 (Python 수렴계산 결과, 제약조건: {res.sizing_constraint})")
    cell = ws.cell(r, 3, res.kpis["debt"])
    cell.font, cell.number_format = BLUE, NUM
    ws.cell(r, 4, "억원")
    _name(wb, "debt_amount", f"Inputs!$C${r}")
    ws.column_dimensions["A"].width = 52
    ws.column_dimensions["B"].width = 2
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 12

    # ---------------------------------------------------------------- CashFlow
    cf = wb.create_sheet("CashFlow")
    first_col = 4  # D
    cols = [get_column_letter(first_col + t) for t in range(N)]
    D, last = cols[0], cols[-1]
    E = cols[1] if N > 1 else cols[0]
    cf["A1"] = "연간 현금흐름 (단위: 억원)"
    cf["A1"].font = Font(bold=True, size=14)

    order = [
        ("year", "연도", ""), ("ops", "운영 여부 (1=운영)", ""), ("opyr", "운영 연차", ""),
        ("contract", "고정가격계약 기간 여부", ""),
        ("_s1", "■ 발전·매출", None),
        ("gen", "발전량", "MWh"), ("price", "판매단가", "원/kWh"), ("rev", "매출", "억원"),
        ("opex", "OPEX", "억원"), ("ins", "보험료", "억원"), ("ebitda", "EBITDA", "억원"),
        ("_s2", "■ 투자·세무", None),
        ("capex", "CAPEX", "억원"), ("dep", "감가상각비", "억원"),
        ("ebt", "법인세차감전이익 (EBITDA − 감가상각 + 이자)", "억원"),
        ("nol_open", "이월결손금 (기초)", "억원"), ("taxable", "과세표준", "억원"),
        ("nol_close", "이월결손금 (기말)", "억원"), ("tax", "법인세", "억원"),
        ("cfads", "CFADS (원리금 상환가능 현금흐름)", "억원"),
        ("_s3", "■ 선순위 대출", None),
        ("debt_open", "대출잔액 (기초)", "억원"), ("draw", "대출 인출", "억원"),
        ("interest", "이자", "억원"), ("principal", "원금상환 (sculpted, Python 값)", "억원"),
        ("debt_close", "대출잔액 (기말)", "억원"), ("ds", "원리금 합계", "억원"),
        ("dscr", "DSCR", "x"),
        ("_s4", "■ 투자자 현금흐름", None),
        ("eq_cf", "Equity 현금흐름", "억원"), ("cum_eq", "누적 Equity 현금흐름", "억원"),
        ("proj_cf", "Project 현금흐름 (세전·무차입)", "억원"),
    ]
    R = {}
    row = 3
    for key, label, unit in order:
        R[key] = row
        cf.cell(row, 1, label)
        if unit is None:
            cf.cell(row, 1).font = BOLD
            for c in range(1, first_col + N):
                cf.cell(row, c).fill = SECTION_FILL
        else:
            cf.cell(row, 2, unit).font = Font(color="666666")
        row += 1

    rw = res.rows
    for t, col in enumerate(cols):
        prev = cols[t - 1] if t > 0 else None
        ref = lambda k: f"{col}{R[k]}"          # noqa: E731
        hdr = lambda k: f"{col}${R[k]}"         # noqa: E731
        cf[ref("year")] = rw["year"][t]
        cf[ref("ops")] = rw["ops"][t]
        cf[ref("opyr")] = rw["opyr"][t]
        cf[ref("contract")] = f"=IF(AND({hdr('opyr')}>=1,{hdr('opyr')}<=contract_years),1,0)"
        cf[ref("gen")] = (f"=capacity_mw*8760*capacity_factor*availability*(1-degradation)^"
                          f"({hdr('opyr')}-1)*{hdr('ops')}")
        cf[ref("price")] = (f"=IF({hdr('ops')}=0,0,IF({hdr('contract')}=1,"
                            f"contract_price*(1+contract_escalation)^({hdr('opyr')}-1),"
                            f"merchant_price*(1+merchant_escalation)^({hdr('opyr')}-1)))")
        cf[ref("rev")] = f"={ref('gen')}*1000*{ref('price')}/100000000"
        cf[ref("opex")] = f"=-opex_per_mw*capacity_mw*(1+opex_escalation)^({hdr('opyr')}-1)*{hdr('ops')}"
        cf[ref("ins")] = f"=-capex_total*insurance_rate*(1+opex_escalation)^({hdr('opyr')}-1)*{hdr('ops')}"
        cf[ref("ebitda")] = f"={ref('rev')}+{ref('opex')}+{ref('ins')}"
        cf[ref("capex")] = f"=-capex_total*{phase_cells[t]}" if t < C else 0
        cf[ref("dep")] = (f"=IF(AND({hdr('opyr')}>=1,{hdr('opyr')}<=depreciation_years),"
                          f"capex_total/depreciation_years,0)")
        cf[ref("ebt")] = f"={ref('ebitda')}-{ref('dep')}+{ref('interest')}"
        cf[ref("nol_open")] = 0 if prev is None else f"={prev}{R['nol_close']}"
        cf[ref("taxable")] = f"=MAX(0,{ref('ebt')}-{ref('nol_open')})"
        cf[ref("nol_close")] = f"=MAX(0,{ref('nol_open')}-{ref('ebt')})"
        cf[ref("tax")] = f"=-{ref('taxable')}*tax_rate"
        cf[ref("cfads")] = f"={ref('ebitda')}+{ref('tax')}"
        cf[ref("debt_open")] = 0 if prev is None else f"={prev}{R['debt_close']}"
        cf[ref("draw")] = f"=debt_amount*{phase_cells[t]}" if t < C else 0
        cf[ref("interest")] = (f"=IF(AND({hdr('opyr')}>=1,{hdr('opyr')}<=debt_tenor),"
                               f"-{ref('debt_open')}*interest_rate,0)")
        pc = cf[ref("principal")]
        pc.value = rw["principal"][t]
        pc.font = BLUE
        cf[ref("debt_close")] = f"={ref('debt_open')}+{ref('draw')}+{ref('principal')}"
        cf[ref("ds")] = f"={ref('interest')}+{ref('principal')}"
        cf[ref("dscr")] = (f"=IF(AND({hdr('opyr')}>=1,{hdr('opyr')}<=debt_tenor,{ref('ds')}<0),"
                           f"{ref('cfads')}/-{ref('ds')},\"\")")
        cf[ref("eq_cf")] = (f"={ref('capex')}+{ref('draw')}+{ref('cfads')}"
                            f"+{ref('interest')}+{ref('principal')}")
        cf[ref("cum_eq")] = f"={ref('eq_cf')}" if prev is None else f"={prev}{R['cum_eq']}+{ref('eq_cf')}"
        cf[ref("proj_cf")] = f"={ref('capex')}+{ref('ebitda')}"

        for key, _, unit in order:
            if unit is None:
                continue
            c = cf[f"{col}{R[key]}"]
            c.number_format = {"MWh": NUM, "원/kWh": NUM1, "x": X}.get(unit, NUM)
            if key in ("year", "ops", "opyr", "contract"):
                c.number_format = "0"
            c.alignment = Alignment(horizontal="right")
        cf.column_dimensions[col].width = 11
    for key in ("year",):
        for col in cols:
            cf[f"{col}{R[key]}"].font = HEAD
            cf[f"{col}{R[key]}"].fill = HEAD_FILL
    for key in ("ebitda", "cfads", "eq_cf"):
        for c in range(1, first_col + N):
            cf.cell(R[key], c).font = BOLD
            cf.cell(R[key], c).border = Border(top=THIN)
    cf.column_dimensions["A"].width = 44
    cf.column_dimensions["B"].width = 9
    cf.column_dimensions["C"].width = 2
    cf.freeze_panes = f"{D}4"

    def rng(key: str, a: str = D, b: str = last) -> str:
        return f"CashFlow!${a}${R[key]}:${b}${R[key]}"

    # ----------------------------------------------------------------- Summary
    sm = wb.create_sheet("Summary", 0)
    sm["A1"] = f"{inp.project_name} — 요약 (Summary)"
    sm["A1"].font = Font(bold=True, size=14)
    sm["A2"] = "모든 KPI는 CashFlow 시트를 참조하는 Excel 수식입니다. 단위: 억원"
    sm["A2"].font = Font(italic=True, color="666666")
    tenor_end = cols[min(C + inp.debt_tenor, N) - 1]
    cod = cols[C] if N > C else D
    kpi_rows = [
        ("Equity IRR", f"=IRR({rng('eq_cf')})", PCT),
        ("Project IRR (세전·무차입)", f"=IRR({rng('proj_cf')})", PCT),
        ("최소 DSCR", f"=MIN({rng('dscr')})", X),
        ("평균 DSCR", f"=AVERAGE({rng('dscr')})", X),
        ("LLCR", f"=NPV(interest_rate,{rng('cfads', cod, tenor_end)})/debt_amount", X),
        ("총 CAPEX", "=capex_total", NUM),
        ("선순위 대출", "=debt_amount", NUM),
        ("자기자본 (Equity)", "=capex_total-debt_amount", NUM),
        ("차입비율 (Gearing)", "=debt_amount/capex_total", PCT),
        ("Equity NPV (자기자본비용 할인)",
         f"=CashFlow!{D}{R['eq_cf']}+NPV(cost_of_equity,{rng('eq_cf', E)})", NUM),
        ("LCOE (원/kWh)",
         f"=(-(CashFlow!{D}{R['capex']}+NPV(discount_rate,{rng('capex', E)}))"
         f"-(CashFlow!{D}{R['opex']}+CashFlow!{D}{R['ins']}+NPV(discount_rate,{rng('opex', E)})"
         f"+NPV(discount_rate,{rng('ins', E)})))*100000000"
         f"/((CashFlow!{D}{R['gen']}+NPV(discount_rate,{rng('gen', E)}))*1000)", NUM1),
        ("운영 1년차 발전량 (GWh)", f"=CashFlow!{cod}{R['gen']}/1000", NUM1),
        ("운영 1년차 매출", f"=CashFlow!{cod}{R['rev']}", NUM),
        ("운영 1년차 EBITDA", f"=CashFlow!{cod}{R['ebitda']}", NUM),
        ("대출 만기 시 잔액 (0이어야 정상)", f"=CashFlow!{tenor_end}{R['debt_close']}", NUM1),
    ]
    rr = 4
    sm.cell(rr, 1, "지표").font = HEAD
    sm.cell(rr, 2, "값").font = HEAD
    sm.cell(rr, 1).fill = sm.cell(rr, 2).fill = HEAD_FILL
    rr += 1
    for label, formula, fmt in kpi_rows:
        sm.cell(rr, 1, label)
        c = sm.cell(rr, 2, formula)
        c.number_format, c.fill = fmt, KPI_FILL
        rr += 1
    sm.cell(rr, 1, "투자회수기간 (착공 기준, 년) — Python 계산값")
    c = sm.cell(rr, 2, res.kpis["payback_years"])
    c.number_format, c.font = "0.0", BLUE
    rr += 1
    sm.cell(rr, 1, "부채 규모 제약조건 — Python 계산값")
    sm.cell(rr, 2, "목표 DSCR" if res.sizing_constraint == "DSCR" else "최대 차입비율").font = BLUE
    rr += 2
    notes = [
        "모델 메모",
        "· 부채 규모 = min(목표 DSCR로 조각화한 원리금의 현재가치, CAPEX × 최대 차입비율)",
        "· 이자 ↔ 법인세 ↔ CFADS 순환참조는 Python에서 수렴 계산 후 원금상환액을 값으로 입력(실무의 copy-paste 매크로 방식)",
        "· 건설기간 이자(IDC)·개발비는 MW당 CAPEX에 포함된 것으로 단순화, DSRA·운영자금은 미반영(다음 버전)",
        "· 출처: github.com/BryanBYChoi/infra-deal-lab — 교육·참고용 예시이며 투자 권유가 아닙니다.",
    ]
    for i, n in enumerate(notes):
        sm.cell(rr + i, 1, n).font = BOLD if i == 0 else Font(color="444444")
    sm.column_dimensions["A"].width = 48
    sm.column_dimensions["B"].width = 16

    # ------------------------------------------------------------- Sensitivity
    se = wb.create_sheet("Sensitivity")
    se["A1"] = "민감도 분석 — Equity IRR (Python 계산값, 시나리오마다 부채 재산정)"
    se["A1"].font = Font(bold=True, size=14)
    heads = ["변수", "하락 시 입력값", "상승 시 입력값", "Equity IRR (하락)", "Equity IRR (기준)",
             "Equity IRR (상승)", "부채 (하락)", "부채 (상승)"]
    for j, h in enumerate(heads, start=1):
        c = se.cell(3, j, h)
        c.font, c.fill = HEAD, HEAD_FILL
    for i, s in enumerate(sensitivity(inp), start=4):
        vals = [s["driver"], s["low_input"], s["high_input"], s["equity_irr_low"],
                s["base_equity_irr"], s["equity_irr_high"], s["debt_low"], s["debt_high"]]
        fmts = [None, "0.0000", "0.0000", PCT, PCT, PCT, NUM, NUM]
        for j, (v, f) in enumerate(zip(vals, fmts), start=1):
            c = se.cell(i, j, v)
            if f:
                c.number_format = f
    for j, w in enumerate([22, 14, 14, 16, 16, 16, 14, 14], start=1):
        se.column_dimensions[get_column_letter(j)].width = w
    return wb


def to_excel_bytes(inp: PFInputs, result: Optional[PFResult] = None) -> bytes:
    buf = io.BytesIO()
    build_workbook(inp, result).save(buf)
    return buf.getvalue()
