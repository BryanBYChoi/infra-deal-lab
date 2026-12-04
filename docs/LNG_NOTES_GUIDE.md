# LNG 밸류체인 리서치 노트 가이드

『LNG 밸류체인』(2019) 개정을 대비해 LNG 산업 동향을 **격주**로 정리하고, 웹앱(`/lng_notes`)에 게시하는 방법입니다.
형식은 해상풍력·ESS 노트([RESEARCH_NOTES_GUIDE.md](RESEARCH_NOTES_GUIDE.md))와 같고, 노트·차트 폴더와 호 번호는 별도로 관리합니다.

## 구조

```
research/lng/
  notes/                    # 1호 = 마크다운 파일 1개, 파일명 YYYY-MM-DD-주제.md
  data/
    charts.json             # 차트 이름 → title·unit·kind·source
    이름.csv                 # label,value
dealab/research/lng.py      # 노트 읽기, 개정 메모 추출·누적본, 발행용 마크다운
views/lng_notes.py          # Streamlit 페이지 (/lng_notes)
tests/test_lng_notes.py
```

## 새 호 추가하기

1. `research/lng/notes/YYYY-MM-DD-주제.md`를 만듭니다. front matter 필수 항목: `title`, `date`, `issue`(직전 호+1), `tags`, `summary`.
   태그는 밸류체인 구간을 우선 씁니다: `생산·액화, 해상운송, 조선, 터미널·유통, 벙커링, 연료규제, 가격` + 국가·기관명.
2. 본문 구성(최신 호를 따릅니다):
   `## 이번 호 핵심`(5줄 내외) → 구간별 본문(공급·가격·생산·해상운송/조선·벙커링·규제) → `## 실무 관점 체크포인트`
   → `## 『LNG 밸류체인』 개정 메모`(필수) → `## 다음 호까지 지켜볼 일정` → `## 출처`(필수).
3. 차트: 본문에 `<!-- chart:이름 -->`를 넣고 `research/lng/data/이름.csv`(`label,value`)와 `charts.json` 항목을 추가합니다.
   이 시리즈에는 PF 모델 표시(`<!-- model -->`)를 쓰지 않습니다.
4. `python -m pytest -q`로 확인하고 커밋합니다.

## 개정 메모

각 호의 `## 『LNG 밸류체인』 개정 메모`는 책 개정 때 반영할 사실·사례·통계를 구간별로 적는 곳입니다.
페이지 사이드바의 **개정 메모 누적본 내려받기**로 전 호의 메모를 발간 순서대로 한 파일로 받을 수 있습니다.

## 작성 원칙

- 특정 상장 종목·펀드의 매수·매도 의견, 목표가, 수익 보장 표현을 쓰지 않습니다. 기업은 수주·투자결정 등 사실만 씁니다.
- 모든 수치는 출처가 확인된 것만 쓰고, 기사 문장을 그대로 옮기지 않고 요약·재구성합니다.
- 비공개 자료는 쓰지 않습니다.
