# Infra Deal Lab 🌊

인프라·에너지 투자 실무의 **재무모델과 딜 검토 도구**를 오픈소스로 구현합니다.
웹에서 가정을 바꿔 결과를 바로 확인하고, **수식이 살아 있는 Excel**로 내려받아 검증할 수 있습니다.

*Open-source financial models and deal-review tools for infrastructure & energy investing — interactive web app with formula-driven Excel export.*

> ⚠️ 모든 수치는 교육·참고용 **가상 예시**이며 투자 권유나 자문이 아닙니다.

---

## 모듈

| 상태 | 모듈 | 내용 |
|---|---|---|
| ✅ | **해상풍력 PF 모델** | 목표 DSCR 기준 원리금 조각화(sculpting), 차입비율 한도, 법인세·이월결손금, Equity/Project IRR, DSCR·LLCR, LCOE, 민감도, Excel 내보내기 |
| 🔜 | LBO · DCF · 3-Statement | 인수금융 구조, IRR·회수기간, 투자심의 요약 자동 생성 |
| 🔜 | 진술보장보험(W&I) 계산기 | 보상한도·자기부담금·보험료가 거래가격과 매수인 손실에 주는 영향 |
| 🔜 | LLM 투자계약 검토 PoC | SPA·주주간계약 핵심 조항 추출과 위험도 표시 |
| 🔜 | 해상풍력·ESS 월간 리서치 | 전력거래소 SMP·REC 공공데이터 기반 자동 리포트 |

## 해상풍력 PF 모델 — 무엇을 계산하나

```
발전량 ─▶ 매출 ─▶ EBITDA ─▶ 법인세 ─▶ CFADS ─▶ 원리금(조각화) ─▶ 주주 현금흐름
                     ▲                    │
                     └──── 이자 ◀─ 부채 규모 ◀┘   (순환참조 → 반복 계산으로 수렴)
```

- **부채 규모** = min( 목표 DSCR로 조각화한 원리금의 현재가치, CAPEX × 최대 차입비율 )
- **Excel 내보내기**: Inputs(이름 정의) → CashFlow(전 항목 수식) → Summary(`=IRR`, `=NPV`, `=MIN` …) → Sensitivity
- **검증**: Excel 수식을 LibreOffice로 재계산해 Python 결과와 비교 — Equity IRR·DSCR·LLCR·LCOE 오차 < 1e-9

자세한 방법론: [`docs/PF_MODEL_GUIDE.md`](docs/PF_MODEL_GUIDE.md)

## 로컬 실행

```bash
git clone https://github.com/BryanBYChoi/infra-deal-lab.git
cd infra-deal-lab
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Python에서 직접 쓰기:

```python
from dealab.pf import PFInputs, run_model
from dealab.pf.excel import build_workbook

inp = PFInputs(capacity_mw=500, capex_per_mw=42, contract_price=175, target_dscr=1.30)
res = run_model(inp)
print(res.kpis["equity_irr"], res.kpis["min_dscr"], res.sizing_constraint)
build_workbook(inp, res).save("pf_model.xlsx")
```

테스트:

```bash
pip install -r requirements-dev.txt
pytest -q      # LibreOffice가 있으면 Excel 수식 재계산 검증까지 실행
```

## 배포 (Streamlit Community Cloud)

1. [share.streamlit.io](https://share.streamlit.io)에 GitHub 계정으로 로그인
2. **Create app** → 저장소 `BryanBYChoi/infra-deal-lab`, 브랜치 `main`, 파일 `streamlit_app.py`
3. **Deploy** — 이후 `main`에 push할 때마다 자동 재배포

## 구조

```
streamlit_app.py          # 웹앱 진입점 (멀티페이지)
views/                    # 화면: 홈, 해상풍력 PF
dealab/pf/model.py        # 계산 엔진 (순수 Python, 의존성 없음)
dealab/pf/excel.py        # 수식 기반 Excel 생성
docs/PF_MODEL_GUIDE.md    # 방법론 가이드 (교육자료)
tests/                    # pytest + Excel 재계산 검증
```

## 만든 사람

**최병열 (Bryan Choi)** — 미국회계사(AICPA, WA) · 기계/조선기술사 · AI 석사
해상풍력 JV 재무관리(TotalEnergies), 조선 3사 PMI(PwC), Cross-border M&A·JV(한진중공업)

## License

MIT
