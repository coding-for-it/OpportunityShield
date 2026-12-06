"""Simple Streamlit frontend for OpportunityShield.

It does not touch the database. It only talks to the FastAPI backend over HTTP,
exactly like Swagger UI does.

Run (backend must already be running):
    python -m streamlit run frontend/streamlit_app.py
"""

import os

import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT_SECONDS = 15

EXAMPLE_SCAM = (
    "Congratulations! You have been selected for a work-from-home job with a salary of "
    "₹50,000 per month. Pay ₹2,000 as a registration fee to confirm your position immediately."
)

st.set_page_config(page_title="OpportunityShield", page_icon="🛡️", layout="centered")


# ----------------------------------------------------------------------------------
# Helpers for talking to the API
# ----------------------------------------------------------------------------------
def call_api(method: str, path: str, **kwargs):
    """Send a request to the backend. Returns the response, or None if it can't be reached."""
    headers = kwargs.pop("headers", {})
    token = st.session_state.get("token")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        return requests.request(
            method, f"{API_URL}{path}", headers=headers, timeout=TIMEOUT_SECONDS, **kwargs
        )
    except requests.exceptions.RequestException:
        st.error(f"Cannot reach the API at {API_URL}. Is the backend running?")
        return None


def error_message(response) -> str:
    """Turn an error response from the API into a readable sentence."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        return f"Unexpected error (HTTP {response.status_code})."
    if isinstance(detail, list):  # validation errors (422) come as a list
        return "; ".join(item.get("msg", "Invalid input").removeprefix("Value error, ") for item in detail)
    return str(detail)


def logout(notice: str | None = None):
    for key in ("token", "email", "last_result"):
        st.session_state.pop(key, None)
    if notice:
        st.session_state["notice"] = notice


def session_expired():
    """Called when the API says 401 while we thought we were logged in."""
    logout("Your session expired. Please log in again.")
    st.rerun()


# ----------------------------------------------------------------------------------
# Login / Register screen
# ----------------------------------------------------------------------------------
def do_login(email: str, password: str) -> bool:
    # The login route expects form data, and calls the email field "username".
    response = call_api("POST", "/auth/login", data={"username": email, "password": password})
    if response is None:
        return False
    if response.status_code == 200:
        st.session_state["token"] = response.json()["access_token"]
        st.session_state["email"] = email.strip().lower()
        return True
    st.error(error_message(response))
    return False


def show_login_screen():
    st.title("🛡️ OpportunityShield")
    st.write("Check emails and job offers for warning signs of fraud.")

    if notice := st.session_state.pop("notice", None):
        st.warning(notice)

    login_tab, register_tab = st.tabs(["Log in", "Create account"])

    with login_tab:
        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Log in", type="primary")
        if submitted:
            if not email or not password:
                st.error("Please enter your email and password.")
            elif do_login(email, password):
                st.rerun()

    with register_tab:
        with st.form("register_form"):
            name = st.text_input("Name", key="register_name")
            email = st.text_input("Email", key="register_email")
            password = st.text_input(
                "Password (at least 8 characters)", type="password", key="register_password"
            )
            submitted = st.form_submit_button("Create account", type="primary")
        if submitted:
            response = call_api(
                "POST", "/auth/register", json={"name": name, "email": email, "password": password}
            )
            if response is not None:
                if response.status_code == 201:
                    if do_login(email, password):
                        st.rerun()
                else:
                    st.error(error_message(response))


# ----------------------------------------------------------------------------------
# Showing a result
# ----------------------------------------------------------------------------------
def show_result(analysis: dict):
    level = analysis["risk_level"]
    headline = f"{level}  |  Risk score {analysis['risk_score']}/100 ({analysis['risk_score_label']})"
    if level == "Potentially Fraudulent":
        st.error(headline, icon="🚨")
    elif level == "Suspicious":
        st.warning(headline, icon="⚠️")
    else:
        st.success(headline, icon="✅")

    st.progress(min(analysis["risk_score"], 100) / 100)

    if analysis["warning_signs"]:
        st.subheader("Warning signs found")
        for sign in analysis["warning_signs"]:
            st.markdown(f"- {sign}")
    else:
        st.write("No warning signs were detected by the rules.")

    st.subheader("Recommendation")
    st.info(analysis["recommendation"])
    st.caption(
        "This is a rule-based risk assessment, not a guarantee. "
        "Always verify the company independently."
    )


# ----------------------------------------------------------------------------------
# Tab 1: analyse
# ----------------------------------------------------------------------------------
def set_example():
    st.session_state["content"] = EXAMPLE_SCAM


def show_analyze_tab():
    st.write("Paste the email, message, or job offer you received.")
    st.text_area("Email / offer text", height=220, key="content", placeholder="Paste here...")

    col_analyze, col_example = st.columns([1, 1])
    analyze_clicked = col_analyze.button("Analyze", type="primary", width="stretch")
    col_example.button("Use an example", on_click=set_example, width="stretch")

    if analyze_clicked:
        content = st.session_state.get("content", "").strip()
        if len(content) < 20:
            st.error("Please paste at least 20 characters of the message.")
        else:
            with st.spinner("Analyzing..."):
                response = call_api("POST", "/analysis", json={"content": content})
            if response is not None:
                if response.status_code == 201:
                    st.session_state["last_result"] = response.json()
                elif response.status_code == 401:
                    session_expired()
                else:
                    st.error(error_message(response))

    if "last_result" in st.session_state:
        st.divider()
        show_result(st.session_state["last_result"])


# ----------------------------------------------------------------------------------
# Tab 2: history
# ----------------------------------------------------------------------------------
def show_history_tab():
    limit = st.selectbox("How many recent analyses to show", [10, 25, 50], key="history_limit")
    response = call_api("GET", "/analysis", params={"limit": limit})
    if response is None:
        return
    if response.status_code == 401:
        session_expired()
    if response.status_code != 200:
        st.error(error_message(response))
        return

    rows = response.json()
    if not rows:
        st.info("No analyses yet. Use the Analyze tab to check your first message.")
        return

    st.dataframe(
        [
            {
                "ID": r["id"],
                "Risk level": r["risk_level"],
                "Score": r["risk_score"],
                "Preview": r["content_preview"],
                "Date (UTC)": r["created_at"][:16].replace("T", " "),
            }
            for r in rows
        ],
        hide_index=True,
        width="stretch",
    )

    st.subheader("View details")
    labels = {r["id"]: f"#{r['id']} - {r['risk_level']} ({r['risk_score']}/100)" for r in rows}
    chosen_id = st.selectbox(
        "Pick an analysis", list(labels), format_func=labels.get, key="history_selected"
    )

    detail = call_api("GET", f"/analysis/{chosen_id}")
    if detail is None:
        return
    if detail.status_code == 401:
        session_expired()
    if detail.status_code != 200:
        st.error(error_message(detail))
        return

    analysis = detail.json()
    with st.expander("Submitted text"):
        st.text(analysis["content"])  # st.text shows it exactly as written
    show_result(analysis)

    if st.button("Delete this analysis", key="delete_button"):
        deleted = call_api("DELETE", f"/analysis/{chosen_id}")
        if deleted is not None and deleted.status_code == 204:
            st.session_state.pop("last_result", None)
            st.rerun()
        elif deleted is not None:
            st.error(error_message(deleted))


# ----------------------------------------------------------------------------------
# Main: decide which screen to show
# ----------------------------------------------------------------------------------
def main():
    if "token" not in st.session_state:
        show_login_screen()
        return

    with st.sidebar:
        st.write(f"Logged in as **{st.session_state.get('email', '')}**")
        if st.button("Log out"):
            logout()
            st.rerun()

    st.title("🛡️ OpportunityShield")
    analyze_tab, history_tab = st.tabs(["Analyze", "My history"])
    with analyze_tab:
        show_analyze_tab()
    with history_tab:
        show_history_tab()


main()
