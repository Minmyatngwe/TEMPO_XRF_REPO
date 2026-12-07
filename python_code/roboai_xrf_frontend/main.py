import base64
from pathlib import Path

import streamlit as st

from theme import apply_roboai_libs_theme
from state import (
    configuration_fingerprint,
    init_state,
    reset_all,
    update_geant4_process_state,
)

from components.setup_page import render_setup_page
from components.tube_page import render_tube_page
from components.detector_page import render_detector_page
from components.physics_page import render_physics_page
from components.run_page import render_run_page
from components.results_page import render_results_page
from components.docs_page import render_docs_page
import uuid 
from database.database_function import check_user_exist,insert_new_user,last_login,check_daily_quota,connect_db
from datetime import datetime

from contextlib import closing
from zoneinfo import ZoneInfo

import sqlite3


st.set_page_config(
    page_title="RoboAI XRF",
    page_icon="⚛",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parent
LOGO_PATH = BASE_DIR / "assets" / "roboai_logo.png"
COMPUTATION_TIME_S=10800 

PAGES = {
    "Setup": render_setup_page,
    "X-ray tube": render_tube_page,
    "Detector": render_detector_page,
    "Physics": render_physics_page,
    "Build & run": render_run_page,
    "Results": render_results_page,
}

DATABASE_PATH=BASE_DIR/"database"/"roboai_xrf.db"


@st.cache_data
def _logo_base64() -> str:
    return base64.b64encode(
        LOGO_PATH.read_bytes()
    ).decode("utf-8")


def render_logo(css_class: str) -> None:
    st.markdown(
        f"""
        <div class="{css_class}">
            <img
                src="data:image/png;base64,{_logo_base64()}"
                alt="RoboAI"
            >
        </div>
        """,
        unsafe_allow_html=True,
    )

def _require_login() -> None:
    if st.user.is_logged_in:
        return

    # Hide sidebar on login screen
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] {
            display: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    render_logo("roboai-main-logo")

    left, center, right = st.columns([1, 1.4, 1])

    with center:
        st.title("RoboAI XRF")
        st.write("X-ray fluorescence simulation platform")
        st.write("Sign in to access your computing workspace.")

        if st.button(
            "Sign in with Google",
            type="primary",
            use_container_width=True,
        ):
            st.login()
    

    st.stop()
def _register_user(db,cursor):
    google_subid = st.user["sub"]
    exist, user = check_user_exist(cursor, google_subid)

    if st.session_state.get("login_recorded_for") == google_subid:
        return user


    if not exist:
        insert_new_user(
            db,
            cursor,
            st.user["name"],
            st.user["email"],
            google_subid,
            uuid.uuid4().hex,
            
            datetime.now().isoformat()
        )

        exist, user = check_user_exist(cursor, google_subid)

        st.success("Account registered successfully!")

    last_login(
        db,
        cursor,
        user[0],
        datetime.now().isoformat()
    )

    st.session_state["login_recorded_for"] = google_subid
    return user
def _get_user_computation(user_id):

    today = datetime.now(
        ZoneInfo("Europe/Helsinki")
    ).date().isoformat()

    with closing(sqlite3.connect(DATABASE_PATH, timeout=30)) as db:
        with db:
            cursor = db.cursor()

            computation = check_daily_quota(
                db, cursor, user_id, today
            )

            return computation

@st.fragment(run_every="10s")
def show_computation_quota(user_id):
    quota = _get_user_computation(user_id)

    if quota is None:
        return

    limit, used, reserved = quota

    remaining = max(0, limit - used - reserved)
    used_percent = min(100, (used + reserved) / limit * 100) if limit > 0 else 100

    st.write(f"**{remaining / 60:.0f} min remaining**")

    st.markdown(
        f"""
        <div style="
            height: 14px;
            border-radius: 8px;
            background: linear-gradient(
                to right,
                #ef4444 {used_percent}%,
                #22c55e {used_percent}%
            );
        "></div>
        """,
        unsafe_allow_html=True,
    )

def _simulation_is_current() -> bool:
    simulation = st.session_state.simulation
    compiled_fingerprint = st.session_state.compiled_fingerprint

    if simulation is None or compiled_fingerprint is None:
        return False

    return (
        compiled_fingerprint
        == configuration_fingerprint(
            st.session_state.ui_config
        )
    )

def _open_docs() -> None:
    st.session_state.show_docs = True


def _leave_docs() -> None:
    st.session_state.show_docs = False
def _render_active_configuration() -> None:
    st.caption("Active configuration")

    loaded_name = st.session_state.loaded_config_name
    imported = st.session_state.config_was_imported

    if imported and loaded_name:
        st.markdown(f"**📄 {loaded_name}**")
        st.caption("Imported RoboAI configuration")
        return

    st.markdown("**Example defaults**")
    st.caption("Using frontend default configuration")
def _render_simulation_status() -> None:
    st.caption("Simulation status")

    simulation = st.session_state.simulation

    if st.session_state.geant4_running:
        process = st.session_state.geant4_process

        if process is not None:
            st.markdown(
                f"🟣 **Running** · PID {process.pid}"
            )
        else:
            st.markdown("🟣 **Running**")

        return

    if simulation is None:
        st.markdown("⚪ **Not compiled**")
        return

    if not _simulation_is_current():
        st.markdown("🟡 **Configuration changed**")
        st.caption(
            "Build & compile again before running."
        )
        return

    if st.session_state.geant4_stopped:
        st.markdown("🟠 **Previous run stopped**")
        return

    if st.session_state.run_complete:
        st.markdown("🟢 **Quantitative run complete**")
        return

    st.markdown("🔵 **Compiled**")

def _render_sidebar(user) -> str:
    with st.sidebar:
        render_logo("roboai-sidebar-logo")

        st.markdown(
            '<div class="sidebar-product-name">'
            "XRF Simulation"
            "</div>",
            unsafe_allow_html=True,
        )

        st.caption(
            "Geant4 XRF simulation interface"
        )

        # Authenticated user
        st.caption(
            f"Signed in as {st.user.get('name', 'User')}"
        )

        st.caption(st.user.get("email", ""))

        if st.button(
            "Sign out",
            use_container_width=True,
        ):
            st.logout()

        st.divider()
        show_computation_quota(user[0])
        st.divider()

        st.button(
            "Documentation",
            use_container_width=True,
            key="open_documentation",
            on_click=_open_docs,
        )

        st.divider()

        page = st.radio(
            "Navigation",
            options=list(PAGES),
            label_visibility="collapsed",
            key="navigation_page",
            on_change=_leave_docs,
        )

        st.divider()

        _render_active_configuration()

        st.divider()

        _render_simulation_status()

        st.divider()

        st.button(
            "Reset to example defaults",
            use_container_width=True,
            on_click=reset_all,
        )

    return page

def main() -> None:
    db,cursor=connect_db()
    apply_roboai_libs_theme()
    _require_login()
    user= _register_user(db,cursor)
    st.session_state["user"]=user
    #_get_user_computation(db,cursor,user)
    init_state()

    update_geant4_process_state()

    page = _render_sidebar(user)
    db.close()

    render_logo("roboai-main-logo")

    if st.session_state.show_docs:
        render_docs_page()
        return

    PAGES[page]()


if __name__ == "__main__":
    main()