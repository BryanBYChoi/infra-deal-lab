"""Infra Deal Lab — Streamlit 진입점."""
import streamlit as st

st.set_page_config(page_title="Infra Deal Lab", page_icon="🌊", layout="wide")

pages = [
    st.Page("views/home.py", title="홈", icon="🏠", default=True, url_path="home"),
    st.Page("views/offshore_wind_pf.py", title="해상풍력 PF 모델", icon="🌊", url_path="offshore_wind_pf"),
    st.Page("views/lbo_dcf.py", title="LBO · DCF · 투자심의", icon="🏭", url_path="lbo_dcf"),
    st.Page("views/contract_review.py", title="투자계약 검토 (LLM)", icon="⚖️", url_path="contract_review"),
    st.Page("views/wi_calculator.py", title="W&I 보험 계산기", icon="🛡️", url_path="wi_calculator"),
    st.Page("views/research_notes.py", title="해상풍력·ESS 리서치 노트", icon="📰", url_path="research_notes"),
    st.Page("views/lng_notes.py", title="LNG 밸류체인 리서치 노트", icon="🚢", url_path="lng_notes"),
    st.Page("views/shipbuilding_reports.py", title="조선·해양방산 리서치 리포트", icon="⚓", url_path="shipbuilding_reports"),
    st.Page("views/citations.py", title="인용생성기", icon="📚", url_path="citations"),
]
st.navigation(pages).run()
