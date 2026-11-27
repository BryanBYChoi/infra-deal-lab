"""Infra Deal Lab — Streamlit 진입점."""
import streamlit as st

st.set_page_config(page_title="Infra Deal Lab", page_icon="🌊", layout="wide")

pages = [
    st.Page("views/home.py", title="홈", icon="🏠", default=True),
    st.Page("views/offshore_wind_pf.py", title="해상풍력 PF 모델", icon="🌊"),
]
st.navigation(pages).run()
