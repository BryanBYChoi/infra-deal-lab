import streamlit as st

st.title("Infra Deal Lab")
st.markdown(
    "인프라·에너지 투자 실무에서 쓰는 **재무모델과 딜 검토 도구**를 오픈소스로 구현하는 프로젝트입니다.  \n"
    "웹에서 가정을 바꿔 바로 결과를 보고, **수식이 살아 있는 Excel**로 내려받아 검증할 수 있습니다."
)

st.subheader("모듈")
modules = [
    ("✅", "해상풍력 PF 모델", "목표 DSCR 기준 원리금 조각화(sculpting), 차입비율 한도, 법인세·결손금, "
     "Equity/Project IRR, DSCR·LLCR, LCOE, 민감도, Excel 내보내기"),
    ("✅", "LBO · 3-Statement · DCF", "Sources & Uses, 대차가 맞는 3-Statement, 의무상환·cash sweep, "
     "IRR·MOIC·가치창출 분해, DCF 교차검증, Excel 내보내기, 투자심의 요약(Word) 자동 생성"),
    ("✅", "진술보장보험(W&I) 계산기", "보험 없음 / W&I+분담 / Clean exit 세 구조의 매수인·매도인·보험사 부담을 몬테카를로로 비교, "
     "꼬리 위험(VaR)과 Clean exit 가격 조정 근거, 계약 검토 샘플 조건 연동"),
    ("✅", "투자계약 검토 (LLM PoC)", "SPA 18개 핵심 조항(진술보장·한도·청구기간·MAC·W&I 등)을 규칙 기반 + Claude 구조화 출력으로 "
     "매수인 관점 검토, 조항 간 상호작용 위험과 협상 포인트, Word 보고서"),
    ("✅", "해상풍력·ESS 리서치 노트", "정책·입찰·전력시장 동향을 정리한 정기 노트. 본문 안에서 PF 모델과 연결해 "
     "입찰가·CAPEX별 지분수익률을 바로 확인, 뉴스레터·블로그 발행용 마크다운 내보내기"),
    ("✅", "LNG 밸류체인 리서치 노트", "생산·액화, 해상운송·조선, 터미널·유통, LNG 벙커링, 연료 규제 동향을 격주로 정리. "
     "호마다 『LNG 밸류체인』 개정 메모를 쌓고 누적본으로 내려받기"),
    ("✅", "조선·해양방산 리서치 리포트", "한국·세계 조선 수주·선가·수주잔량과 해군 함정·방산 사업 동향을 격주로 정리, "
     "월간 요약 내려받기"),
    ("✅", "인용생성기", "LNG·조선방산 리포트의 출처를 학술지 각주·참고문헌 형식(국내→외국, 앞의 글 처리)으로 변환, "
     "주소·날짜·제목 누락과 2차 인용 점검, 주소 연결 확인, DOI로 외국 논문 서지 조회"),
]
for status, name, desc in modules:
    st.markdown(f"{status} **{name}** — {desc}")

st.page_link("views/offshore_wind_pf.py", label="해상풍력 PF 모델 열기 →", icon="🌊")
st.page_link("views/lbo_dcf.py", label="LBO · DCF · 투자심의 열기 →", icon="🏭")
st.page_link("views/contract_review.py", label="투자계약 검토 (LLM) 열기 →", icon="⚖️")
st.page_link("views/wi_calculator.py", label="W&I 보험 계산기 열기 →", icon="🛡️")
st.page_link("views/research_notes.py", label="해상풍력·ESS 리서치 노트 열기 →", icon="📰")
st.page_link("views/lng_notes.py", label="LNG 밸류체인 리서치 노트 열기 →", icon="🚢")
st.page_link("views/shipbuilding_reports.py", label="조선·해양방산 리서치 리포트 열기 →", icon="⚓")
st.page_link("views/citations.py", label="인용생성기 열기 →", icon="📚")

st.divider()
st.caption(
    "만든 사람: 최병열 (Bryan Choi) · 미국회계사(AICPA, WA) · 기계/조선기술사 · AI 석사 · "
    "[GitHub](https://github.com/BryanBYChoi/infra-deal-lab)  \n"
    "모든 수치는 교육·참고용 가상 예시이며 투자 권유나 자문이 아닙니다."
)
