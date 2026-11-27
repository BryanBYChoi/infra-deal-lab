# LBO · 3-Statement · DCF 모델 — 방법론 가이드

> 코드: [`dealab/lbo/model.py`](../dealab/lbo/model.py) · Excel: [`dealab/lbo/excel.py`](../dealab/lbo/excel.py) · 투자심의 요약: [`dealab/lbo/memo.py`](../dealab/lbo/memo.py)

## 1. 흐름

```
Sources & Uses ─▶ 손익계산서 ─▶ 현금흐름표 ─▶ 부채 상환(의무상환 + cash sweep) ─▶ 재무상태표(대차 검증)
                                                                   │
                                     회수(Exit EV − 순차입금) ─▶ IRR · MOIC · 가치창출 분해
                                     무차입 FCF ─▶ DCF(영구성장 / Exit 배수) ─▶ 인수가 교차검증
```

0년차 = 인수 종결 시점(LTM), 1~H년차 = 보유기간. 금액 단위 억원.

## 2. Sources & Uses

| Uses | Sources |
|---|---|
| 인수 EV = Entry 배수 × LTM EBITDA (cash-free debt-free) | 선순위 대출 = 선순위 배수 × LTM EBITDA |
| 거래 수수료 = EV × 수수료율 | 후순위 대출 = 후순위 배수 × LTM EBITDA |
| 금융 수수료 = 총차입 × 수수료율 | **스폰서 출자 = Uses 합계 − 차입금** (plug) |
| 재무상태표 최소현금 | |

수수료는 비용 처리(인수 시점 자본에서 차감), 영업권 = EV − 순운전자본 − 유형자산.

## 3. 3-Statement 연결

- **손익**: 매출 = 전년 × (1+성장률), EBITDA = 매출 × 마진, 이자 = **기초잔액 × 금리**, 법인세 = max(0, EBT) × 세율
- **현금흐름**: 영업CF = 순이익 + 감가상각 − 순운전자본 증가, 투자CF = −CAPEX
- **재무상태표**: 현금·순운전자본·유형자산(전년 + CAPEX − 감가상각)·영업권 = 차입금 + 자본(전년 + 순이익)
- 매년 **자산 − (부채+자본) = 0** 을 검증합니다. 이자를 기초잔액으로 계산하므로 순환참조가 없습니다.

## 4. 부채 스케줄

1. 선순위 의무상환 = min(기초잔액, 최초 원금 × 연간 상환율)
2. Sweep 가능 현금 = 기초현금 + 부채상환 전 현금흐름 − 의무상환 − 최소현금
3. Cash sweep = max(0, min(가능 현금 × sweep 비율, 남은 선순위))
4. 후순위는 만기 일시상환 → 회수 시 순차입금으로 차감

## 5. 회수와 수익률

- Exit EV = Exit 배수 × H년차 EBITDA, Exit 지분가치 = Exit EV − 순차입금
- IRR = [−출자, 0, …, Exit 지분가치]의 IRR, MOIC = Exit 지분가치 ÷ 출자
- **가치창출 분해** (합계 = 지분가치 증가, 항등식으로 검증)
  - EBITDA 성장 = Entry 배수 × (Exit EBITDA − LTM EBITDA)
  - 배수 변화 = (Exit 배수 − Entry 배수) × Exit EBITDA
  - 순차입금 감소 = 인수 시 순차입금 − 회수 시 순차입금
  - 수수료 = −(거래 + 금융 수수료)

## 6. DCF 교차검증

- 무차입 FCF = EBIT × (1 − 세율) + 감가상각 − CAPEX − 순운전자본 증가
- 기업가치 = Σ FCF/(1+WACC)^t + 잔존가치/(1+WACC)^H
  - 영구성장법: 잔존가치 = FCF_H × (1+g) ÷ (WACC − g)
  - Exit 배수법: 잔존가치 = Exit 배수 × EBITDA_H
- 인수 EV가 DCF보다 높으면 시너지·통제권 프리미엄의 근거가, 낮으면 숨은 위험 여부 확인이 필요합니다.

## 7. 투자심의 요약 (Word 자동 생성)

거래 개요, 핵심 지표, Sources & Uses, 재무 전망, 가치창출 분해, 인수금융 구조, IRR 민감도,
**규칙 기반 검토 포인트**(배수 확대 의존도, 마진 개선 가정, 레버리지·이자보상, 잔존가치 비중, DCF 대비 프리미엄)와
실사 체크리스트(QoE, 운전자본 peg, CAPEX 구분, SPA 진술보장·W&I, 인수금융 재무약정)를 채웁니다.
심의 의견란은 작성자가 직접 씁니다.

## 8. 단순화한 부분

- 리볼버(한도대출) 미반영 — 현금이 음수가 되면 경고
- 이월결손금, 수수료 상각, 이자수익, 배당·자본재조정(recap) 미반영
- 후순위 PIK, 경영진 지분(MIP), 분기 단위 모델은 다음 버전 과제

## 9. 검증

`tests/test_lbo.py`: 매년 대차 일치, Sources = Uses, 가치창출 분해 항등식, cash sweep 한도,
그리고 Excel 수식을 LibreOffice로 재계산해 IRR·MOIC·DCF가 Python과 1e-9 이내로 일치하는지 확인합니다.
