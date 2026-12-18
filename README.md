# Infra Deal Lab 🌊

인프라·에너지 투자 실무의 **재무모델과 딜 검토 도구**를 오픈소스로 구현합니다.
웹에서 가정을 바꿔 결과를 바로 확인하고, **수식이 살아 있는 Excel**로 내려받아 검증할 수 있습니다.

*Open-source financial models and deal-review tools for infrastructure & energy investing — interactive web app with formula-driven Excel export.*

### 👉 웹앱 바로 쓰기: **[infra-deal-lab-bryan.streamlit.app](https://infra-deal-lab-bryan.streamlit.app/)**

> ⚠️ 모든 수치는 교육·참고용 **가상 예시**이며 투자 권유나 자문이 아닙니다.

---

## 모듈

| 상태 | 모듈 | 내용 |
|---|---|---|
| ✅ | **해상풍력 PF 모델** | 목표 DSCR 기준 원리금 조각화(sculpting), 차입비율 한도, 법인세·이월결손금, Equity/Project IRR, DSCR·LLCR, LCOE, 민감도, Excel 내보내기 |
| ✅ | **LBO · 3-Statement · DCF** | Sources & Uses, 대차가 맞는 3-Statement, 의무상환·cash sweep, IRR·MOIC·가치창출 분해, DCF 교차검증, Excel 내보내기, **투자심의 요약(Word) 자동 생성** |
| ✅ | **진술보장보험(W&I) 계산기** | 보험 없음 / W&I+분담 / Clean exit 세 구조의 부담을 몬테카를로로 비교, 꼬리 위험(VaR)·Clean exit 가격 조정 근거, 부담 주체 표 Excel 수식 |
| ✅ | **투자계약 검토 (LLM PoC)** | SPA 18개 핵심 조항을 규칙 기반 + Claude 구조화 출력으로 매수인 관점 검토, 조항 간 상호작용 위험·협상 포인트, Word 보고서 |
| ✅ | **해상풍력·ESS 리서치 노트** | 정책·입찰·전력시장 동향 정기 노트(마크다운 아카이브), 본문 안에서 PF 모델과 연결해 입찰가·CAPEX별 Equity IRR 확인, 뉴스레터·블로그 발행용 내보내기 |
| ✅ | **LNG 밸류체인 리서치 노트** | 생산·액화, 해상운송·조선, 터미널·유통, 벙커링, 연료 규제 동향 격주 노트, 『LNG 밸류체인』 개정 메모의 장별 누적본 |
| ✅ | **조선·해양방산 리서치 리포트** | 조선 수주·선가·수주잔량과 해군 함정·방산 사업 동향 격주 리포트, 월간 요약 |
| ✅ | **인용생성기** | 리포트 출처를 학술지 각주·참고문헌 형식으로 변환(국내→외국, 앞의 글), 주소·날짜·제목 누락과 2차 인용 점검, 주소 연결 확인, DOI 조회 |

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

## LBO · 3-Statement · DCF — 무엇을 계산하나

```
Sources & Uses ─▶ 손익 ─▶ 현금흐름 ─▶ 부채 상환(의무상환 + cash sweep) ─▶ 재무상태표(매년 대차 검증)
                         회수(Exit EV − 순차입금) ─▶ IRR · MOIC · 가치창출 분해
                         무차입 FCF ─▶ DCF(영구성장 / Exit 배수) ─▶ 인수가 교차검증 ─▶ 투자심의 요약(Word)
```

- 이자는 기초잔액 기준 → 순환참조 없이 **부채 스케줄까지 전부 Excel 수식**
- 가치창출 분해: EBITDA 성장 / 배수 변화 / 순차입금 감소 / 수수료 (합계 = 지분가치 증가, 테스트로 검증)
- 투자심의 요약: 핵심 지표·S&U·재무전망·민감도 표와 **규칙 기반 검토 포인트**(배수 확대 의존도, 마진 가정, 레버리지, 잔존가치 비중, DCF 대비 프리미엄) + 실사 체크리스트

자세한 방법론: [`docs/LBO_DCF_GUIDE.md`](docs/LBO_DCF_GUIDE.md)

## 투자계약 검토 (LLM PoC) — 어떻게 동작하나

```
PDF·DOCX·TXT ─▶ 조항 분할 ─▶ ① 규칙 기반 1차 검토 (키워드·숫자 추출, 즉시·무료)
                          └▶ ② Claude 정밀 검토 (forced tool call → 18개 항목 JSON, 원문 인용·조항 번호)
                                ─▶ 규칙 vs LLM 비교 ─▶ Word 보고서 / JSON
```

- 매수인 관점 18개 항목: 진술보장 범위·지식한정·한도·바스켓·청구기간·특별손해배상·인지 사항 배제·MAC·Financing out·가격조정·W&I 등
- 계약서는 `<contract>` 데이터로만 취급(프롬프트 인젝션 방지), 모든 판단에 원문 인용 요구
- 샘플: 매수인에게 불리한 조항 조합을 일부러 넣은 **가상** 주식매매계약서
- 운영: 소유자 키(Secrets, 세션당 횟수·길이 제한) 또는 사용자 본인 키(BYOK)

자세한 설계: [`docs/CONTRACT_REVIEW_GUIDE.md`](docs/CONTRACT_REVIEW_GUIDE.md)

## 진술보장보험(W&I) 계산기 — 무엇을 보여주나

- 같은 손실 시나리오(포아송 건수 × 로그정규 규모)에서 **보험 없음 / W&I + 자기부담금 분담 / W&I + Clean exit** 비교
- 평균 비용(보험료 + 기대 손실)과 **꼬리 위험(95·99% VaR, 초과확률)** 을 함께 표시 — W&I는 꼬리 위험을 넘기는 상품
- Clean exit로 매도인이 덜어내는 기대 부담 = 매수인의 **가격 조정 요구 근거**
- W&I 면책 유형(인지 사항·환경 등)은 특별손해배상으로만 회수 — 계약 검토 모듈과 연결(샘플 SPA 조건 자동 추출)

자세한 방법론: [`docs/WI_GUIDE.md`](docs/WI_GUIDE.md)

## 해상풍력·ESS 리서치 노트

- `research/notes/*.md` 한 파일이 한 호 — front matter(제목·날짜·호수·태그·요약) + 마크다운 본문
- 본문에 `<!-- chart:이름 -->`, `<!-- model -->` 표시를 넣으면 차트와 PF 모델 시나리오가 그 자리에 표시
- 입찰가(상한가 대비 할인율) × CAPEX별 Equity IRR·부채·DSCR, 목표 IRR을 지키는 최대 할인율 계산
- 산업·정책 분석만 다루고 종목 매수·매도 의견은 쓰지 않음(유사투자자문 해당 방지)

작성·배포 방법: [`docs/RESEARCH_NOTES_GUIDE.md`](docs/RESEARCH_NOTES_GUIDE.md)

## 인용생성기

- LNG·조선방산(·해상풍력) 노트의 `## 출처`를 읽어 학술지 작성요령(「선박건조금융법정책연구」 11·12항) 형식의 각주와 참고문헌으로 변환
- 주소·날짜·제목 누락, 백과사전 인용, 2차 인용(원출처 확인 필요), 발간일보다 늦은 출처를 점검
- 같은 기사 재인용은 `앞의 글(주 n)`, 참고문헌은 국내(가나다) → 외국(ABC), 영문 게재지는 이탤릭
- 주소 연결 확인, DOI로 외국 논문 서지 조회(Crossref)

사용법: [`docs/CITATIONS_GUIDE.md`](docs/CITATIONS_GUIDE.md)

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

from dealab.lbo import LBOInputs, run_lbo
from dealab.lbo.memo import build_memo

deal = LBOInputs(entry_multiple=9.0, senior_multiple=3.5, sub_multiple=1.0)
r = run_lbo(deal)
print(r.returns["irr"], r.returns["moic"], r.dcf["ev_gordon"])
build_memo(deal, r, author="최병열").save("IC_memo.docx")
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
4. (계약 검토 LLM용, 선택) App settings → **Secrets**에 [`.streamlit/secrets.toml.example`](.streamlit/secrets.toml.example) 형식으로 `ANTHROPIC_API_KEY` 입력

## 구조

```
streamlit_app.py          # 웹앱 진입점 (멀티페이지)
views/                    # 화면: 홈, 해상풍력 PF, LBO·DCF
dealab/pf/                # PF 계산 엔진(순수 Python) · 수식 기반 Excel
dealab/lbo/               # LBO·3-Statement·DCF 엔진 · Excel · 투자심의 요약(Word)
dealab/contract/          # 계약 검토: 규칙 엔진 · Claude 구조화 검토 · Word 보고서 · 가상 샘플
dealab/wi/                # W&I 계산기: 손실 배분 · 몬테카를로 · Excel
dealab/research/          # 리서치 노트 로더 · 노트↔PF 모델 시나리오 · 발행용 내보내기
research/notes/           # 리서치 노트 원문 (1호 = 1파일)
research/data/            # 노트 차트 데이터(CSV)
docs/                     # 방법론 가이드 (교육자료)
tests/                    # pytest + Excel 재계산 검증
```

## 만든 사람

**최병열 (Bryan Choi)** — 미국회계사(AICPA, WA) · 기계/조선기술사 · AI 석사
해상풍력 JV 재무관리(TotalEnergies), 조선 3사 PMI(PwC), Cross-border M&A·JV(한진중공업)

## License

MIT
