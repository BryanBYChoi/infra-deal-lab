import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dealab.wi import STRUCTURES, WIInputs, allocate, allocation_table, run_wi, simulate_losses  # noqa: E402
from dealab.wi.excel import build_workbook  # noqa: E402

BASE = WIInputs()


@pytest.mark.parametrize("s", list(STRUCTURES))
@pytest.mark.parametrize("inp", [BASE, replace(BASE, basket_deductible=False, specific_indemnity=True)])
def test_allocation_identity(s, inp):
    cov = np.linspace(0, 400, 81)
    exc = np.linspace(0, 100, 81)
    a = allocate(cov, exc, inp, s)
    assert np.allclose(a["seller"] + a["insurer"] + a["buyer"], cov + exc)
    assert (a["seller"] >= -1e-12).all() and (a["insurer"] >= -1e-12).all() and (a["buyer"] >= -1e-12).all()
    assert (a["insurer"] <= inp.limit + 1e-9).all()


def test_structure_specifics():
    a = allocate(100.0, 0.0, BASE, "A")          # 공제형: min(67.5, 100 − 13.5)
    assert float(a["seller"]) == pytest.approx(min(BASE.cap, 100 - BASE.basket))
    t = allocate(20.0, 0.0, replace(BASE, basket_deductible=False), "A")   # 전액형: 바스켓 넘으면 전액
    assert float(t["seller"]) == pytest.approx(20.0)
    c = allocate(np.array([5.0, 50.0, 500.0]), 0.0, BASE, "C")
    assert np.all(c["seller"] == 0)
    assert float(c["insurer"][2]) == pytest.approx(BASE.limit)
    b = allocate(5.0, 0.0, BASE, "B")             # 자기부담금(6.75) 안: 매도인 50%
    assert float(b["seller"]) == pytest.approx(2.5) and float(b["insurer"]) == 0


def test_simulation_reproducible_and_consistent():
    c1, e1, s1, t1 = simulate_losses(BASE)
    c2, e2, s2, t2 = simulate_losses(BASE)
    assert np.array_equal(t1, t2)
    assert np.allclose(c1 + e1 + s1, t1)
    r = run_wi(BASE)
    assert r["structures"]["C"]["seller_pay"]["mean"] == 0
    assert r["structures"]["C"]["buyer_loss"]["p99"] < r["structures"]["A"]["buyer_loss"]["p99"]   # 꼬리 축소
    assert 0 < r["prob_any_claim"] < 1


def test_premium_and_specific_indemnity_effects():
    r0 = run_wi(BASE)
    r1 = run_wi(replace(BASE, specific_indemnity=True, si_cap_pct=0.2))
    assert r1["structures"]["C"]["buyer_loss"]["mean"] < r0["structures"]["C"]["buyer_loss"]["mean"]
    r2 = run_wi(replace(BASE, seller_premium_share=0.5))
    assert r2["structures"]["C"]["premium_buyer"] == pytest.approx(BASE.premium / 2)


def test_validation():
    with pytest.raises(ValueError):
        run_wi(replace(BASE, wi_limit_pct=1.5))


def _soffice():
    return shutil.which("soffice") or shutil.which("libreoffice")


@pytest.mark.skipif(_soffice() is None, reason="LibreOffice 미설치")
@pytest.mark.parametrize("inp", [BASE, replace(BASE, basket_deductible=False, seller_retention_share=0.3, de_minimis=5.0)])
def test_excel_allocation_matches_python(inp, tmp_path):
    from openpyxl import load_workbook

    src = tmp_path / "wi.xlsx"
    build_workbook(inp).save(src)
    out = tmp_path / "out"
    subprocess.run([_soffice(), "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=180)
    ws = load_workbook(out / "wi.xlsx", data_only=True)["Allocation"]
    for i, row in enumerate(allocation_table(inp)):
        r = 4 + i
        py = [row["A"]["seller"], row["A"]["buyer"], row["B"]["seller"], row["B"]["insurer"],
              row["B"]["buyer"], row["C"]["insurer"], row["C"]["buyer"]]
        xl = [ws.cell(r, c).value for c in (4, 5, 6, 7, 8, 9, 10)]
        assert xl == pytest.approx(py, abs=1e-9)
