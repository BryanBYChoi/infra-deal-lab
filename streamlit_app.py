"""Infra Deal Lab — Streamlit 진입점."""
import streamlit as st

st.set_page_config(page_title="Infra Deal Lab", page_icon="🌊", layout="wide")

pages = [
    st.Page("views/home.py", title="홈", icon="🏠", default=True, url_path="home"),
    st.Page("views/offshore_wind_pf.py", title="해상풍력 PF 모델", icon="🌊", url_path="offshore_wind_pf"),
    st.Page("views/lbo_dcf.py", title="LBO · DCF · 투자심의", icon="🏭", url_path="lbo_dcf"),
    st.Page("views/contract_review.py", title="투자계약 검토 (LLM)", icon="⚖️", url_path="contract_review"),
]
st.navigation(pages).run()
