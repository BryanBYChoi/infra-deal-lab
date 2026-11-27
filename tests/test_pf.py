import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dealab.pf import PFInputs, irr, npv, run_model, sensitivity  # noqa: E402
from dealab.pf.excel import build_workbook  # noqa: E402

BASE = PFInputs()
DSCR_CASE = replace(BASE, max_gearing=0.90)       # DSCR이 부채를 결정하는 경우
GEARING_CASE = replace(BASE, max_gearing=0.60)    # 차입비율 한도가 걸리는 경우


def test_irr_matches_known_value():
    # -100 투자 후 3년간 40씩 → IRR ≈ 9.7010%
    assert irr([-100, 40, 40, 40]) == pytest.approx(0.0970102, abs=1e-6)
    assert abs(npv(irr([-100, 40, 40, 40]), [-100, 40, 40, 40])) < 1e-8


def test_dscr_constraint_sculpts_to_target():
    r = run_model(DSCR_CASE)
    assert r.sizing_constraint == "DSCR"
    dscrs = [d for d in r.rows["dscr"] if d is not None]
    assert len(dscrs) == DSCR_CASE.debt_tenor
    assert all(d == pytest.approx(DSCR_CASE.target_dscr, abs=1e-9) for d in dscrs)
    assert r.kpis["llcr"] == pytest.approx(DSCR_CASE.target_dscr, abs=1e-9)


def test_gearing_constraint_caps_debt():
    r = run_model(GEARING_CASE)
    assert r.sizing_constraint == "Gearing"
    assert r.kpis["gearing"] == pytest.approx(0.60, abs=1e-12)
    assert r.kpis["min_dscr"] > GEARING_CASE.target_dscr


@pytest.mark.parametrize("case", [BASE, DSCR_CASE, GEARING_CASE])
def test_debt_fully_repaid_and_equity_identity(case):
    r = run_model(case)
    rw = r.rows
    end = case.construction_years + case.debt_tenor - 1
    assert rw["debt_close"][end] == pytest.approx(0.0, abs=1e-6)
    assert sum(rw["drawdown"]) == pytest.approx(r.kpis["debt"], rel=1e-12)
    # 출자 합계 = CAPEX − 부채
    equity_in = -sum(v for t, v in enumerate(rw["equity_cf"]) if t < case.construction_years)
    assert equity_in == pytest.approx(r.kpis["equity"], rel=1e-9)


def test_tax_never_positive_and_nol_logic():
    r = run_model(replace(BASE, capex_per_mw=60, depreciation_years=5))
    assert all(t <= 0 for t in r.rows["tax"])
    assert any(n > 0 for n in r.rows["nol_close"])   # 초기 결손 발생


def test_sensitivity_directions():
    s = {x["key"]: x for x in sensitivity(BASE)}
    assert s["capex_per_mw"]["equity_irr_low"] > s["capex_per_mw"]["equity_irr_high"]
    assert s["contract_price"]["equity_irr_high"] > s["contract_price"]["equity_irr_low"]
    assert s["interest_rate"]["equity_irr_low"] > s["interest_rate"]["equity_irr_high"]


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        run_model(replace(BASE, capex_phasing=[0.5, 0.4, 0.4]))
    with pytest.raises(ValueError):
        run_model(replace(BASE, debt_tenor=30))


def _soffice():
    return shutil.which("soffice") or shutil.which("libreoffice")


@pytest.mark.skipif(_soffice() is None, reason="LibreOffice 미설치 — Excel 재계산 검증 생략")
@pytest.mark.parametrize("case", [BASE, DSCR_CASE])
def test_excel_formulas_match_python(case, tmp_path):
    from openpyxl import load_workbook

    src = tmp_path / "model.xlsx"
    build_workbook(case).save(src)
    out = tmp_path / "out"
    subprocess.run([_soffice(), "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=180)
    ws = load_workbook(out / "model.xlsx", data_only=True)["Summary"]
    xl = {ws.cell(i, 1).value: ws.cell(i, 2).value for i in range(5, 25)}
    k = run_model(case).kpis
    for label, key in [("Equity IRR", "equity_irr"), ("최소 DSCR", "min_dscr"), ("LLCR", "llcr"),
                       ("LCOE (원/kWh)", "lcoe"), ("Project IRR (세전·무차입)", "project_irr_pretax")]:
        assert xl[label] == pytest.approx(k[key], abs=1e-9), label
