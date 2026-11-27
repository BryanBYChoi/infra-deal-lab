"""W&I 계산기 Excel 내보내기 — 손실 규모별 부담 주체 표는 Excel 수식, 시뮬레이션 요약은 Python 값."""
from __future__ import annotations

import io
from typing import Dict, Optional

import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

from .model import LOSS_GRID_PCT, STRUCTURES, WIInputs, run_wi

BLUE = Font(color="1F4FBF")
BOLD = Font(bold=True)
HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3A5F")
SEC = PatternFill("solid", fgColor="E8EEF6")
NUM = '#,##0.00;[Red](#,##0.00);"-"'
PCT = '0.00%'

INPUTS = [
    ("deal_value", "매매대금", "억원", NUM),
    ("seller_cap_pct", "SPA 매도인 배상한도 (매매대금 대비)", "%", PCT),
    ("basket_pct", "바스켓 (매매대금 대비)", "%", PCT),
    ("basket_deductible", "바스켓 공제형 여부 (1=공제형, 0=전액형)", "", "0"),
    ("de_minimis", "건당 최소청구금액", "억원", NUM),
    ("wi_limit_pct", "W&I 보상한도 (매매대금 대비)", "%", PCT),
    ("retention_pct", "W&I 자기부담금 (매매대금 대비)", "%", PCT),
    ("premium_rate", "보험료율 (보상한도 대비)", "%", PCT),
    ("seller_premium_share", "매도인 보험료 분담 비율", "%", PCT),
    ("seller_retention_share", "구조 B: 자기부담금 매도인 분담 비율", "%", PCT),
]


def _name(wb, n, ref):
    wb.defined_names[n] = DefinedName(n, attr_text=ref)


def build_workbook(inp: WIInputs, result: Optional[Dict] = None) -> Workbook:
    res = result or run_wi(inp)
    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = "진술보장보험(W&I) 계산기 — 가정"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "파란 글씨 = 입력값. 단위: 억원. 교육·참고용 예시이며 보험·법률 자문이 아닙니다."
    ws["A2"].font = Font(italic=True, color="666666")
    r = 4
    for key, label, unit, fmt in INPUTS:
        ws.cell(r, 1, label)
        v = getattr(inp, key)
        c = ws.cell(r, 3, int(v) if isinstance(v, bool) else v)
        c.font, c.number_format = BLUE, fmt
        ws.cell(r, 4, unit)
        _name(wb, key, f"Inputs!$C${r}")
        r += 1
    r += 1
    for key, label, f in [("cap_amt", "매도인 배상한도 금액", "=seller_cap_pct*deal_value"),
                          ("basket_amt", "바스켓 금액", "=basket_pct*deal_value"),
                          ("limit_amt", "W&I 보상한도 금액", "=wi_limit_pct*deal_value"),
                          ("retention_amt", "W&I 자기부담금 금액", "=retention_pct*deal_value"),
                          ("premium_amt", "W&I 보험료", "=limit_amt*premium_rate")]:
        ws.cell(r, 1, label)
        ws.cell(r, 3, f).number_format = NUM
        ws.cell(r, 4, "억원")
        _name(wb, key, f"Inputs!$C${r}")
        r += 1
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["C"].width = 14

    # ------------------------------------------------ 부담 주체 표 (수식)
    tb = wb.create_sheet("Allocation")
    tb["A1"] = "단일 청구 손실 규모별 부담 주체 (Excel 수식, W&I 보장 유형 손실 기준)"
    tb["A1"].font = Font(bold=True, size=14)
    heads = ["손실/매매대금", "손실액", "청구가능액",
             "A 매도인", "A 매수인",
             "B 매도인", "B 보험사", "B 매수인",
             "C 보험사", "C 매수인"]
    for j, h in enumerate(heads, 1):
        c = tb.cell(3, j, h)
        c.font, c.fill = HEAD, HEAD_FILL
    for i, p in enumerate(LOSS_GRID_PCT):
        row = 4 + i
        tb.cell(row, 1, p).number_format = PCT
        tb.cell(row, 1).font = BLUE
        L, Cc = f"B{row}", f"C{row}"
        f = {
            2: f"=A{row}*deal_value",
            3: f"=IF({L}>=de_minimis,{L},0)",
            4: f"=IF(basket_deductible=1,MIN(cap_amt,MAX(0,{Cc}-basket_amt)),IF({Cc}>basket_amt,MIN(cap_amt,{Cc}),0))",
            5: f"={L}-D{row}",
            6: f"=MIN({Cc},retention_amt)*seller_retention_share",
            7: f"=MIN(limit_amt,MAX(0,{Cc}-retention_amt))",
            8: f"={L}-F{row}-G{row}",
            9: f"=MIN(limit_amt,MAX(0,{Cc}-retention_amt))",
            10: f"={L}-I{row}",
        }
        for col, formula in f.items():
            tb.cell(row, col, formula).number_format = NUM
    for j in range(1, 11):
        tb.column_dimensions[get_column_letter(j)].width = 13

    # ------------------------------------------------ 시뮬레이션 요약 (값)
    sm = wb.create_sheet("Simulation", 0)
    sm["A1"] = "몬테카를로 시뮬레이션 요약 (Python 계산값)"
    sm["A1"].font = Font(bold=True, size=14)
    sm["A2"] = (f"청구 건수 포아송 λ={inp.claim_frequency}, 건당 손실 로그정규(중앙값 매매대금의 "
                f"{inp.severity_median_pct:.2%}, σ={inp.severity_sigma}), 면책 유형 비율 {inp.excluded_share:.0%}, "
                f"{inp.simulations:,}회, seed={inp.seed}")
    sm["A2"].font = Font(italic=True, color="666666")
    rows = [
        ("보험료 (매수인 부담)", lambda s: s["premium_buyer"]),
        ("매수인 기대 손실 부담", lambda s: s["buyer_loss"]["mean"]),
        ("매수인 기대 총비용 (보험료 + 손실)", lambda s: s["buyer_total_cost_mean"]),
        ("매수인 손실 95% VaR", lambda s: s["buyer_loss"]["p95"]),
        ("매수인 손실 99% VaR", lambda s: s["buyer_loss"]["p99"]),
        ("매수인 손실이 매매대금 1% 초과할 확률", lambda s: s["buyer_loss"]["prob_over_1pct"]),
        ("매도인 기대 부담 (보험료 분담 포함)", lambda s: s["seller_total_cost_mean"]),
        ("보험사 기대 지급액", lambda s: s["insurer_pay"]["mean"]),
        ("보험사 기대 손해율 (지급/보험료)", lambda s: s["insurer_loss_ratio"]),
    ]
    sm.cell(4, 1, "지표").font = HEAD
    sm.cell(4, 1).fill = HEAD_FILL
    for j, s in enumerate(STRUCTURES, 2):
        c = sm.cell(4, j, STRUCTURES[s])
        c.font, c.fill = HEAD, HEAD_FILL
    for i, (label, fn) in enumerate(rows, 5):
        sm.cell(i, 1, label)
        for j, s in enumerate(STRUCTURES, 2):
            v = fn(res["structures"][s])
            c = sm.cell(i, j, v)
            c.number_format = PCT if ("확률" in label or "손해율" in label) else NUM
    k = 5 + len(rows) + 1
    sm.cell(k, 1, "Clean exit로 매도인이 덜어내는 기대 부담").font = BOLD
    sm.cell(k, 2, res["clean_exit_value_to_seller"]).number_format = NUM
    sm.cell(k + 1, 1, "구조 C 선택 시 매수인 기대 비용 증가분 (가격 조정 요구 근거)").font = BOLD
    sm.cell(k + 1, 2, res["fair_price_concession_C"]).number_format = NUM
    sm.column_dimensions["A"].width = 46
    for j in range(2, 5):
        sm.column_dimensions[get_column_letter(j)].width = 30

    # 초과확률 곡선 데이터
    ex = wb.create_sheet("Exceedance")
    ex["A1"] = "매수인 손실 초과확률 P(손실 > x)"
    ex["A1"].font = BOLD
    xs = np.linspace(0, max(float(np.quantile(res["samples"]["A"], 0.995)), 1.0), 30)
    ex.cell(3, 1, "x (억원)").font = BOLD
    for j, s in enumerate(STRUCTURES, 2):
        ex.cell(3, j, s).font = BOLD
    for i, x in enumerate(xs, 4):
        ex.cell(i, 1, float(x)).number_format = NUM
        for j, s in enumerate(STRUCTURES, 2):
            ex.cell(i, j, float((res["samples"][s] > x).mean())).number_format = PCT
    return wb


def to_excel_bytes(inp: WIInputs, result: Optional[Dict] = None) -> bytes:
    buf = io.BytesIO()
    build_workbook(inp, result).save(buf)
    return buf.getvalue()
