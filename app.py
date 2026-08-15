import streamlit as st

from meeting_hub import db, ui

db.init_db()
st.set_page_config(page_title="Meeting Hub", layout="wide")

if "page" not in st.session_state:
    st.session_state.page = "home"

if st.session_state.page == "home":
    ui.render_home()
else:
    ui.render_wizard()
