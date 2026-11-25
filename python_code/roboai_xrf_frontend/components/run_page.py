from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from database.database_function import connect_db, check_daily_quota, finland_now,simulation_submitted,update_simulation_status
from builder import build_simulation

REPO_PATH = Path(__file__).resolve().parents[3]
if str(REPO_PATH) not in sys.path:
    sys.path.append(str(REPO_PATH))

from cluster_jobs.cluster_config import (
    MAX_CHUNKS_PER_NODE,
    discover_nodes,
    estimate_node_throughput,
    load_queue_benchmark_recommendation,
    load_throughput_calibration,
    recommend_chunks_per_node,
)
from components.common import page_header
from state import configuration_fingerprint, stop_geant4_process


# Configuration and cluster discovery

def _simulation_is_current() -> bool:
    if st.session_state.get("simulation") is None:
        return False

    return st.session_state.get("compiled_fingerprint") == configuration_fingerprint(
        st.session_state.ui_config
    )


@st.cache_data(ttl=30, show_spinner=False)
def _cluster_inventory() -> tuple[tuple[str, ...], str, str | None]:
    inventory = discover_nodes()
    return inventory.nodes, inventory.source, inventory.warning


@st.cache_data(ttl=30, show_spinner=False)
def _calibrated_throughput(config_dir: str, workers: int):
    return load_throughput_calibration(Path(config_dir), workers)


@st.cache_data(ttl=30, show_spinner=False)
def _queue_benchmark(config_dir: str, workers: int, nodes: tuple[str, ...], total_events: int):
    return load_queue_benchmark_recommendation(
        Path(config_dir), workers, nodes, total_events
    )


# Process lifecycle and live progress

def _finalize_finished_process() -> None:
    state = st.session_state
    process = state.get("geant4_process")
    if process is None:
        return

    return_code = process.poll()
    if return_code is None:
        state.geant4_running = True
        return

    state.geant4_running = False
    state.geant4_process = None
    state.run_complete = False
    state.last_root_file = None

    if return_code != 0:
        state.geant4_error = f"Geant4 exited with code {return_code}."
        return

    sim = state.get("simulation")
    if sim is None:
        state.geant4_error = "Geant4 finished, but the simulation object is no longer available."
        return

    root_file = Path(sim.config_path) / "simulation.root"
    if not root_file.is_file():
        state.geant4_error = f"Geant4 finished, but simulation.root was not found: {root_file}"
        return

    state.geant4_error = None
    state.run_complete = True
    state.last_root_file = str(root_file)


@st.fragment(run_every="1s")
def _running_simulation_panel():
    state = st.session_state
    sim = state.get("simulation")
    process = state.get("geant4_process")

    if process is None:
        st.info("No simulation process found.")
        return

    # Check completion even if no progress has been reported yet.
    if process.poll() is not None:
        _finalize_finished_process()
        st.rerun()
        return

    if sim is None:
        st.warning("No simulation object.")
    else:
        job_id = getattr(sim, "_job_id", None)
        if job_id in (None, -1, "-1", ""):
            st.info("Waiting for Slurm submission...")
        else:
            st.caption(f"Slurm job ID: {job_id}")
            
            if st.session_state.get("simulation_id") is None:
                db,cursor=connect_db()
                try:
                    st.session_state["simulation_id"]=simulation_submitted(
                        db,cursor,st.session_state["user"][0],job_id,"PENDING"
                    )
                finally:
                    db.close()

        completed = getattr(sim, "_tqdm_output", 0) or 0
        total = getattr(sim, "_total_run", 0) or 0
        progress = min(1.0, max(0.0, float(completed) / total)) if total else 0.0
        st.progress(progress, text=f"Geant4: {int(progress * 100)}%")

    if st.button(
        "■ Stop simulation",
        type="primary",
        width="stretch",
        key="stop_geant4_live",
    ):
        stop_geant4_process()
        st.rerun()


# Page settings and actions

def _render_run_settings(run):
    with st.form("run_settings_form"):
        c1, c2 = st.columns([1.4, 1])
        run_name = c1.text_input("Run name", value=run["run_name"])
        workers = c2.number_input(
            "Workers per node", min_value=1, max_value=80,
            value=int(run["number_of_thread"]), step=1,
            help=("Use 40 for one worker per physical core or 80 to use both "
                  "hardware threads on each core. Benchmark both for throughput."),
        )

        c1, c2 = st.columns(2)
        beam_on = c1.number_input(
            "Beam-on events", min_value=2, value=int(run["beam_on"]),
            step=1000, format="%d",
        )

        c1, c2 = st.columns(2)
        vis_beam = c1.number_input(
            "Visualization events", min_value=1,
            value=int(run["vis_beam_on"]), step=1,
        )
        vis_threads = c2.number_input(
            "Visualization threads", min_value=1,
            value=int(run["vis_threads"]), step=1,
        )

        if st.form_submit_button("Save run settings"):
            run.update({
                "run_name": run_name.strip(),
                "beam_on": int(beam_on),
                "number_of_thread": int(workers),
                "vis_beam_on": int(vis_beam),
                "vis_threads": int(vis_threads),
            })
            st.success("Run settings saved.")


def _recommended_run_chunks(run, selected_nodes):
    if not selected_nodes:
        return 1

    workers = int(run["number_of_thread"])
    total_events = int(run["beam_on"])
    config_dir = (
        REPO_PATH / "python_code" / "roboai_xrf_frontend"
        / "runs" / str(run["run_name"]).strip()
    ).resolve()

    calibration = _calibrated_throughput(str(config_dir), workers)
    if calibration is not None:
        throughput = calibration.events_per_second
    else:
        throughput = estimate_node_throughput(workers)

    benchmark = _queue_benchmark(
        str(config_dir), workers, tuple(selected_nodes), total_events,
    )
    if benchmark is not None:
        return benchmark.chunks_per_node

    return recommend_chunks_per_node(
        total_events, len(selected_nodes), workers,
        events_per_second=throughput,
    )


def _render_cluster_settings(run):
    node_options, _, inventory_warning = _cluster_inventory()
    mode = st.radio(
        "Cluster execution", options=("Single node", "Distributed"),
        horizontal=True, key="cluster_execution_mode",
    )

    if mode == "Single node":
        node = st.selectbox(
            "Compute node", options=node_options, key="single_cluster_node",
        )
        selected_nodes = [node] if node else []
        chunks_per_node = 1
    else:
        selected_nodes = st.multiselect(
            "Compute nodes", options=node_options, default=list(node_options),
            key="distributed_cluster_nodes",
            help=("Queued chunks can run on any selected node. Faster nodes take "
                  "more chunks as they become free. The list is refreshed from Slurm."),
        )
        recommended = _recommended_run_chunks(run, selected_nodes)
        sizing_mode = st.radio(
            "Queue sizing", options=("Automatic (recommended)", "Manual"),
            horizontal=True, key="cluster_queue_sizing_mode",
        )

        if sizing_mode == "Automatic (recommended)":
            chunks_per_node = recommended
            label = "chunk" if recommended == 1 else "chunks"
            st.caption(f"Automatic recommendation: {recommended} {label} per selected node.")
        else:
            chunks_per_node = int(st.number_input(
                "Chunks per selected node", min_value=1,
                max_value=MAX_CHUNKS_PER_NODE, value=recommended, step=1,
                key="manual_cluster_chunks_per_node",
                help=("This value is per selected node, not the total. More chunks "
                      "improve load balancing, but short chunks repeat Slurm and "
                      "Geant4 startup overhead."),
            ))

    if inventory_warning:
        st.caption(inventory_warning)

    return selected_nodes, chunks_per_node


def _clear_run_results():
    st.session_state.geant4_error = None
    st.session_state.run_complete = False
    st.session_state.noise_result = None
    st.session_state.last_root_file = None


def _build_run_configuration(cfg):
    try:
        with st.spinner("Building package objects and compiling configuration..."):
            simulation = build_simulation(cfg)
            simulation.compile()

        st.session_state.simulation = simulation
        st.session_state.compiled_fingerprint = configuration_fingerprint(cfg)
        _clear_run_results()

        st.session_state.geant4_process = None
        st.session_state.geant4_running = False
        st.session_state.geant4_stopped = False
        st.session_state.geant4_beam_on = None
        st.session_state.viewer_url = None
        st.session_state.build_success = True
        st.rerun()
    except Exception as exc:
        st.exception(exc)


def _open_run_visualization(run):
    try:
        sim = st.session_state.simulation
        with st.spinner("Running visualization histories..."):
            viewer_url = sim.show_vis(
                beam_on=int(run["vis_beam_on"]),
                number_of_thread=int(run["vis_threads"]),
            )

        # Visualization is not a quantitative simulation.
        _clear_run_results()
        st.session_state.viewer_url = viewer_url or None

        if viewer_url:
            safe_url = json.dumps(str(viewer_url)).replace("<", "\\u003c")
            components.html(
                f"<script>window.parent.open({safe_url}, '_blank');</script>",
                height=0,
            )
            st.success("Visualization generated.", width="stretch")
        else:
            st.warning("Visualization completed, but no viewer URL was returned.", width="stretch")
    except Exception as exc:
        st.exception(exc)


def _remaining_computation_seconds():
    user_id = st.session_state["user"][0]
    today = finland_now().date().isoformat()
    db, cursor = connect_db()
    try:
        quota = check_daily_quota(db, cursor, user_id, today)
    finally:
        db.close()

    if quota is None:
        return 0

    limit_seconds, used_seconds = quota[:2]
    return max(0, int(limit_seconds - used_seconds))


def _launch_geant4_run(run, selected_nodes, chunks_per_node):
    if not selected_nodes:
        st.error("Select at least one compute node.")
        return

    if st.session_state.get("geant4_running", False):
        st.warning("A simulation is already running in this session.")
        return

    try:
        remaining_seconds = _remaining_computation_seconds()
        # Slurm interprets bare integers as minutes, and rounds time limits
        # up to minute resolution. Round down to avoid exceeding this budget.
        remaining_minutes = remaining_seconds // 60
        if remaining_minutes < 1:
            st.warning("Less than one minute of computation quota remains.")
            return

        sim = st.session_state.simulation
        selected_beam_on = int(run["beam_on"])
        # Reset the sentinel so a previous job ID cannot be reused.
        sim._tqdm_output = 0
        process = sim.start_run(
            beam_on=selected_beam_on,
            number_of_thread=int(run["number_of_thread"]),
            cluster_nodes=selected_nodes,
            cluster_chunks_per_node=chunks_per_node,
            time_limit=str(remaining_minutes),
        )
        st.session_state.simulation_id=None
        
    except Exception as exc:
        st.exception(exc)
        return

    # Track the process immediately, even if Slurm has not returned its ID.
    st.session_state.geant4_started_at = time.time()
    st.session_state.geant4_process = process
    st.session_state.geant4_beam_on = selected_beam_on
    st.session_state.geant4_running = True
    st.session_state.geant4_stopped = False
    _clear_run_results()

    # The existing stdout watcher will populate sim._job_id asynchronously.
    st.rerun()


def _render_run_status():
    process = st.session_state.get("geant4_process")
    if process is not None:
        _running_simulation_panel()
    elif st.session_state.get("run_complete", False):
        root_file = st.session_state.get("last_root_file")
        message = f"Simulation complete: {root_file}" if root_file else "Simulation complete."
        st.success(message, width="stretch")
    elif st.session_state.get("geant4_stopped", False):
        st.warning("The previous Geant4 simulation was stopped.", width="stretch")
    elif st.session_state.get("geant4_error"):
        st.error(st.session_state.geant4_error)


def _render_generated_configuration():
    st.subheader("Generated configuration")
    if not _simulation_is_current():
        st.caption("No current compiled configuration.")
        return

    config_path = Path(st.session_state.simulation.config_path) / "config.json"
    if not config_path.is_file():
        st.caption("Compile the configuration to generate config.json.")
        return

    text = config_path.read_text(encoding="utf-8")
    left, right = st.columns([3, 1])
    with left:
        with st.expander("Preview config.json", expanded=False):
            st.json(json.loads(text))
    with right:
        st.download_button(
            "Download config.json", data=text, file_name="config.json",
            mime="application/json", width="stretch",
        )


def render_run_page():
    cfg = st.session_state.ui_config
    run = cfg["run"]
    _finalize_finished_process()

    page_header(
        "Build & run",
        "Compile creates config.json and the SpekPy source. "
        "Run executes the Geant4 backend through the roboaixrf package.",
    )

    _render_run_settings(run)
    st.divider()
    selected_nodes, chunks_per_node = _render_cluster_settings(run)
    st.divider()

    running = st.session_state.get("geant4_running", False)
    actions_disabled = running or not _simulation_is_current()
    c1, c2, c3 = st.columns(3)
    build_clicked = c1.button(
        "1. Build & compile", type="primary", disabled=running, width="stretch",
    )
    vis_clicked = c2.button(
        "2. Open visualization", disabled=actions_disabled, width="stretch",
    )
    run_clicked = c3.button(
        "3. Run Geant4", disabled=actions_disabled, width="stretch",
    )

    if st.session_state.pop("build_success", False):
        st.success("Configuration compiled.", width="stretch")
    if build_clicked:
        _build_run_configuration(cfg)
    if vis_clicked:
        _open_run_visualization(run)

    viewer_url = st.session_state.get("viewer_url")
    if viewer_url and not st.session_state.get("geant4_running", False):
        st.link_button("Open 3D viewer", viewer_url, width="stretch")

    if run_clicked:
        _launch_geant4_run(run, selected_nodes, chunks_per_node)

    _render_run_status()
    st.divider()
    _render_generated_configuration()
