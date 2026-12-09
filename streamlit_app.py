from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


st.set_page_config(page_title="拉美竞品 KOL 监测", layout="wide")
st.markdown(
    """
    <style>
    [data-testid="stMainBlockContainer"] { padding: 0; }
    iframe[title="st.iframe"] { height: calc(100dvh - 60px); }
    </style>
    """,
    unsafe_allow_html=True,
)
dashboard = Path(__file__).parent / "latam-kol-monitor.html"
components.html(dashboard.read_text(encoding="utf-8"), height=900, scrolling=True)
