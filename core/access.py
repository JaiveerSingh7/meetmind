"""Keep a hosted copy private."""
import hmac
import os
from threading import Lock
from time import sleep
from urllib.parse import urlsplit

import streamlit as st


# One guess at a time across all visitors.
GUESS = Lock()


def is_local(context):
    """True only for a browser on the computer that runs the app."""
    return (context.ip_address is None
            and urlsplit(context.url or "").hostname in {"localhost", "127.0.0.1", "::1"})


def require_access():
    """Stop the page unless the visitor is local or knows the password."""
    if st.session_state.get("signed_in"):
        return
    password = os.getenv("MEETMIND_PASSWORD", "")
    if not password:
        if is_local(st.context):
            return
        st.error("This copy is locked. Its owner needs to set MEETMIND_PASSWORD.")
        st.stop()
    st.title("MeetMind")
    with st.form("sign_in"):
        guess = st.text_input("Password", type="password", key="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        with GUESS:
            sleep(1)
            correct = hmac.compare_digest(guess.encode(), password.encode())
        if correct:
            st.session_state.signed_in = True
            st.rerun()
        st.error("That password is not correct.")
    st.stop()
