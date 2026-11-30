# 해상풍력·ESS 리서치 노트 가이드

정기 리서치 노트를 이 저장소에 올리고, 웹앱에서 PF 모델과 연결해 보여준 뒤, 뉴스레터·블로그로 배포하는 방법입니다.

## 구조

```
research/
  notes/                    # 노트 1호 = 마크다운 파일 1개
    2026-11-offshore-wind-ess.md
  data/
    charts.json             # 차트 이름 → 제목·단위·출처
    offshore_wind_tender_volume.csv   # label,value
    ess_cm3_region.csv
dealab/research/
  notes.py                  # 노트 읽기·검증·검색, 발행용 마크다운 생성
  scenarios.py              # 노트 ↔ PF 모델 시나리오 (입찰가 할인율 × CAPEX)
views/research_notes.py     # Streamlit 페이지
tests/test_research.py
```

## 새 호 추가하기

1. `research/notes/YYYY-MM-주제.md` 파일을 만듭니다. 맨 위 front matter는 필수입니다.

```markdown
---
title: 제목
date: 2026-12-31
issue: 2
tags: 해상풍력, ESS, 정책
summary: 한두 문장 요약 (페이지 상단과 뉴스레터 첫 줄에 표시)
model: bid_price          # 선택: 본문에 모델 섹션을 넣을 때
---
본문 (마크다운)
```

2. 본문 안에 아래 표시를 넣으면 그 위치에 차트·모델이 나타납니다. 뉴스레터로 내보낼 때는 자동으로 지워집니다.
   - `<!-- chart:차트이름 -->` — `research/data/차트이름.csv`(열: `label,value`)와 `charts.json` 항목이 있어야 합니다.
   - `<!-- model -->` — 입찰가·CAPEX별 Equity IRR 시나리오 (front matter에 `model: bid_price` 필요).
3. 본문 끝에 `## 출처` 섹션을 반드시 둡니다(테스트가 검사).
4. `pytest tests/test_research.py`로 형식을 확인하고 커밋합니다. 호 번호가 겹치면 오류가 납니다.

## 배포 흐름

| 단계 | 채널 | 내용 |
|---|---|---|
| 원문 | 이 웹앱 (`/research_notes`) | 본문 + 차트 + 인터랙티브 모델, 지난 호 아카이브 |
| 구독 | 스티비 / 메일리 (국문), Substack (영문) | 페이지 하단 **발행용 마크다운 내려받기** → 붙여넣기 |
| 확산 | LinkedIn, 브런치, 네이버 블로그 | 핵심 3~5줄 + 원문 링크 |
| 기고 | 해운·에너지 전문지 | 분기별 좋은 호를 골라 칼럼으로 재구성 |

## 작성 원칙 (컴플라이언스)

- **특정 상장 종목·펀드의 매수·매도 의견을 쓰지 않습니다.** 불특정 다수에게 금융투자상품에 대한 투자 조언을 하면
  유사투자자문업(자본시장법) 신고 대상이 될 수 있습니다. 노트는 산업·정책·프로젝트 경제성 분석에 한정합니다.
- 모델 수치는 가상 가정이라는 점을 명시합니다(페이지와 내보내기에 고지문 자동 포함).
- 모든 수치에 출처를 답니다. 기사·보고서 문장을 그대로 옮기지 말고 요약·재구성합니다.
- 비공개 자료(재직·자문 중 취득한 딜 정보 등)는 쓰지 않습니다.
