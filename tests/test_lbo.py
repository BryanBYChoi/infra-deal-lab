import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dealab.lbo import LBOInputs, irr_grid, run_lbo  # noqa: E402
from dealab.lbo.excel import build_workbook  # noqa: E402
from dealab.lbo.memo import build_memo, review_points  # noqa: E402

BASE = LBOInputs()
CASES = [BASE, replace(BASE, cash_sweep=0.0), replace(BASE, senior_multiple=5.0, sub_multiple=1.5),
         replace(BASE, exit_multiple=11.0, revenue_growth=[0.1] * 7, ebitda_margin=[0.18] * 7)]


@pytest.mark.parametrize("case", CASES)
def test_balance_sheet_balances_every_year(case):
    r = run_lbo(case)
    assert max(abs(x) for x in r.rows["balance_check"]) < 1e-8


@pytest.mark.parametrize("case", CASES)
def test_sources_equal_uses_and_bridge_identity(case):
    r = run_lbo(case)
    su = r.sources_uses
    assert su["sources_total"] == pytest.approx(su["uses_total"], rel=1e-12)
    gain = r.returns["exit_equity"] - su["sponsor_equity"]
    assert r.bridge["합계 (= 지분가치 증가)"] == pytest.approx(gain, rel=1e-9)
    parts = sum(v for k, v in r.bridge.items() if not k.startswith("합계"))
    assert parts == pytest.approx(gain, rel=1e-9)


def test_cash_sweep_reduces_senior_and_respects_min_cash():
    with_sweep, no_sweep = run_lbo(BASE), run_lbo(replace(BASE, cash_sweep=0.0))
    assert with_sweep.rows["senior"][-1] < no_sweep.rows["senior"][-1]
    assert all(c >= BASE.min_cash - 1e-9 for c in with_sweep.rows["cash"])
    assert all(s >= -1e-9 for s in with_sweep.rows["senior"])


def test_irr_moic_consistency_and_grid_monotonic():
    r = run_lbo(BASE)
    H = BASE.years
    assert (1 + r.returns["irr"]) ** H == pytest.approx(r.returns["moic"], rel=1e-9)
    g = irr_grid(BASE, [8.0, 9.0, 10.0], [8.0, 9.0, 10.0])
    assert g[0][2] > g[1][1] > g[2][0]          # 싸게 사서 비싸게 팔수록 IRR ↑


def test_dcf_gordon_formula():
    r = run_lbo(BASE)
    w, gT, H = BASE.wacc, BASE.terminal_growth, BASE.years
    pv = sum(r.rows["ufcf"][t] / (1 + w) ** t for t in range(1, H + 1))
    tv = r.rows["ufcf"][H] * (1 + gT) / (w - gT)
    assert r.dcf["ev_gordon"] == pytest.approx(pv + tv / (1 + w) ** H, rel=1e-12)


def test_validation_and_memo():
    with pytest.raises(ValueError):
        run_lbo(replace(BASE, wacc=0.01, terminal_growth=0.02))
    with pytest.raises(ValueError):
        run_lbo(replace(BASE, ebitda_margin=[0.15]))
    doc = build_memo(BASE, author="테스트")
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "투자심의 요약" in text and "검토 포인트" in text
    pts = review_points(replace(BASE, exit_multiple=11.0), run_lbo(replace(BASE, exit_multiple=11.0)))
    assert any("배수" in p for p in pts)


def _soffice():
    return shutil.which("soffice") or shutil.which("libreoffice")


@pytest.mark.skipif(_soffice() is None, reason="LibreOffice 미설치 — Excel 재계산 검증 생략")
@pytest.mark.parametrize("case", CASES[:3])
def test_excel_formulas_match_python(case, tmp_path):
    from openpyxl import load_workbook

    src = tmp_path / "lbo.xlsx"
    build_workbook(case).save(src)
    out = tmp_path / "out"
    subprocess.run([_soffice(), "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=180)
    ws = load_workbook(out / "lbo.xlsx", data_only=True)["Summary"]
    xl = {ws.cell(i, 1).value: ws.cell(i, 2).value for i in range(4, 50) if ws.cell(i, 1).value}
    r = run_lbo(case)
    for label, v in [("IRR", r.returns["irr"]), ("MOIC", r.returns["moic"]),
                     ("Exit 지분가치", r.returns["exit_equity"]), ("기업가치 (영구성장법)", r.dcf["ev_gordon"]),
                     ("최저 이자보상배율", r.returns["min_int_cover"])]:
        assert xl[label] == pytest.approx(v, rel=1e-9, abs=1e-9), label
    assert abs(xl["대차 검증 최대 오차"]) < 1e-6
