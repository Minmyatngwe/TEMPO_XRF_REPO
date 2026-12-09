from __future__ import annotations

import json
import sys
from pathlib import Path
import jwt
import traceback
import streamlit as st

from database.database_function import connect_db, check_daily_quota, finland_now,check_user_exist
from builder import build_simulation,generate_viewer_access_token
import requests 
import os 
from components.common import page_header
from state import configuration_fingerprint
from builder import _get_simulation_status
from datetime import timedelta


REPO_PATH = Path(__file__).resolve().parents[3]
GEOMETRY_VIEW_API_KEY=st.secrets["api_keys"]["GEOMETRY_VIEW_API_KEY"]
XRAY_TRACK_API_KEY=st.secrets["api_keys"]["XRAY_TRACK_API_KEY"]
RUN_SIMULATION_API_KEY=st.secrets["api_keys"]["RUN_SIMULATION_API_KEY"]
DEBUG_FILE_API_KEY=st.secrets["api_keys"]["DEBUG_FILE_API_KEY"]

storage_path=Path(__file__).resolve().parent.parent/"storage"
if not os.path.ismount(storage_path):
    st.write(storage_path)
    st.error("Storage is not mounted")
    st.stop()
env=os.environ.copy()
env["GEOMETRY_VIEW_API_KEY"] = GEOMETRY_VIEW_API_KEY
env["XRAY_TRACK_API_KEY"] = XRAY_TRACK_API_KEY
env["RUN_SIMULATION_API_KEY"]=RUN_SIMULATION_API_KEY
env["DEBUG_FILE_API_KEY"]=DEBUG_FILE_API_KEY


if str(REPO_PATH) not in sys.path:
    sys.path.append(str(REPO_PATH))

from cluster_jobs.cluster_config import (
    estimate_node_throughput,
    load_queue_benchmark_recommendation,
    load_throughput_calibration,
    recommend_chunks_per_node,
)

host = st.secrets["backend"]["host"]
port = st.secrets["backend"]["port"]

base_url = f"http://{host}:{port}"


def _simulation_is_current() -> bool:
    if st.session_state.get("simulation") is None:
        return False

    return st.session_state.get("compiled_fingerprint") == configuration_fingerprint(
        st.session_state.ui_config
    )


@st.cache_data(ttl=30, show_spinner=False)
def _calibrated_throughput(config_dir: str, workers: int):
    return load_throughput_calibration(Path(config_dir), workers)


@st.cache_data(ttl=30, show_spinner=False)
def _queue_benchmark(config_dir: str, workers: int, nodes: tuple[str, ...], total_events: int):
    return load_queue_benchmark_recommendation(
        Path(config_dir), workers, nodes, total_events
    )


# Page settings and actions
@st.cache_data(ttl=10, show_spinner=False)

def _get_avaliable_nodes():
    try:
        response = requests.get(
            f"{base_url}/get_nodes/debug",
            headers={"x-api-key": RUN_SIMULATION_API_KEY},
            timeout=10,
        )
        response.raise_for_status()
        available_nodes = []
        unavailable_nodes = []

        for n, status in response.json()["nodes"].items():
            if status == "idle":
                available_nodes.append(n)
            else:
                unavailable_nodes.append(n)

        return available_nodes, unavailable_nodes
    except (requests.RequestException, ValueError, KeyError, AttributeError):
        st.error("Could not retrieve cluster nodes.")
        st.stop()

@st.fragment(run_every="10s")
def update_available_nodes():
    available_nodes, unavailable_nodes = _get_avaliable_nodes()

    st.session_state["available_nodes"] = available_nodes
    st.session_state["unavailable_nodes"] = unavailable_nodes

    st.markdown("Cluster availability")

    n1, n2 = st.columns(2)

    with n1:
        with st.container(border=True):
            st.caption("Available nodes")
            st.markdown(
                f"### :green[{len(available_nodes)}]"
            )

    with n2:
        with st.container(border=True):
            st.caption("Unavailable nodes")
            st.markdown(
                f"### :red[{len(unavailable_nodes)}]"
            )

    st.caption(
        f"Total compute nodes: "
        f"{len(available_nodes) + len(unavailable_nodes)}"
    )



@st.fragment(run_every="3s")
def _get_progress_from_backend():

    try:
        simulation = _get_simulation_status()

    except Exception as exc:
        st.exception(exc)
        return


    if simulation is None:
        return

    job_id = simulation["slurm_job_id"]
    merge_id = simulation["merge_job_id"]
    status = (simulation["status"] or "PENDING").upper()
    job_type = simulation["job_type"].upper()
    file_name=Path(simulation["file_path"]).name

    st.caption(f"Slurm job ID: {job_id} | {status}")

    if status == "PENDING":

        st.info("Waiting for compute nodes.")

    elif status == "RUNNING":

        if job_type == "SIMULATION":

            try:
                token=generate_viewer_access_token(st.session_state["user"][-1])
                response = requests.get(
                    f"{base_url}/get_progress/{job_id}/",
                    headers={
                        "x-api-key": RUN_SIMULATION_API_KEY,
                        "Authorization":f"Bearer {token}"
                    },
                    timeout=10
                )

                response.raise_for_status()

                progress = float(
                    response.json().get("completed_percentage", 0)
                )

                progress = min(1.0, max(0.0, progress))

                st.progress(
                    progress,
                    text=f"Simulation progress: {progress:.2%}"
                )   

            except (requests.RequestException, ValueError, TypeError):

                st.warning(
                    "Could not retrieve simulation progress."
                )

        elif job_type == "VIS":

            st.status(
                "Generating visualization...",
                state="running",
                expanded=False
            )
    elif status=="COMPLETED":
        st.success(f"THE SIMULATION FOR {file_name} is completed ")

    if status in ("RUNNING", "PENDING"):

        if st.button("Stop job", key=f"stop_{job_id}"):

            try:
                token = generate_viewer_access_token(
                    user_uuid=st.session_state["user"][-1]
                )

                response = requests.post(
                    f"{base_url}/stop_simulation/{job_id}",
                    headers={
                        "x-api-key": RUN_SIMULATION_API_KEY,
                        "Authorization": f"Bearer {token}"
                    },
                    timeout=30
                )

                response.raise_for_status()

                st.success("Stop request sent.")

            except requests.HTTPError as e:
                st.error(f"HTTP error: {e.response.status_code}")
                st.error(e.response.text)

            except requests.RequestException as e:
                st.error(f"Connection error: {e}")
def _render_run_settings(run):
    c1, c2 = st.columns([1.4, 1])

    with c2:
        update_available_nodes()

    with c1:
        with st.form("run_settings_form"):
            run_name = st.text_input(
                "Run name",
                value=run["run_name"]
            )

            beam_on = st.number_input(
                "Beam-on events",
                min_value=2,
                value=int(run["beam_on"]),
                step=1000,
                max_value=1_000_000_0000,
                format="%d",
            )
            random_seed=st.number_input(
                "Random seed",
                value=int(run["random_seed"])
            )

            if st.session_state["user"][2].strip() == "admin":
                workers = st.number_input(
                    "Workers per node", min_value=1, max_value=80,
                    value=int(run["number_of_thread"]), step=1,
                )
                
            else:
                workers = 75

            if st.form_submit_button("Save run settings"):
                run.update({
                    "run_name": run_name.strip(),
                    "beam_on": int(beam_on),
                    "number_of_thread": int(workers),
                    "random_seed": int(random_seed),
                })

                st.success("Run settings saved.")

def _render_cluster_settings(run):
    user = st.session_state["user"]
    available_nodes = st.session_state["available_nodes"]

    if user[2].strip() == "admin":
        mode = st.radio(
            "Cluster execution", options=("Single node", "Distributed"),
            horizontal=True, key="cluster_execution_mode",
        )

        if mode == "Single node":
            node = st.selectbox(
                "Compute node", options=available_nodes,
                key="single_cluster_node",
            )
            selected_nodes = [node] if node else []
        else:
            selected_nodes = st.multiselect(
                "Compute nodes", options=available_nodes,
                default=list(available_nodes),
                key="distributed_cluster_nodes",
            )
    else:
        selected_nodes = available_nodes[:2] if len(available_nodes) >= 2 else []
        st.caption("Automatic allocation: 2 compute nodes, 75 workers per node.")
        if not selected_nodes:
            st.warning("At least two idle nodes are required.")

    chunks_per_node = _recommended_run_chunks(run, selected_nodes)
    if selected_nodes:
        st.caption(f"Chunks per node: {chunks_per_node} | Total chunks: {len(selected_nodes) * chunks_per_node}")

    return selected_nodes, chunks_per_node

def _recommended_run_chunks(run, selected_nodes):
    if not selected_nodes:
        return 1

    workers = int(run["number_of_thread"])
    total_events = int(run["beam_on"])

    config_dir = (
        REPO_PATH / "python_code" / "roboai_xrf_frontend"
        / "storage" / st.session_state["user"][-1] / str(run["run_name"]).strip()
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
def _clear_run_results():
    st.session_state.geant4_error = None
    st.session_state.run_complete = False
    st.session_state.noise_result = None
    st.session_state.last_root_file = None


def _build_run_configuration(cfg):
    try:
        with st.spinner("Building package objects and compiling configuration..."):
            root_path=REPO_PATH / "python_code" / "roboai_xrf_frontend"/ "storage" 
            print(root_path)
            simulation = build_simulation(cfg,root_path/st.session_state["user"][-1])
            print(simulation)
            simulation.compile()

        st.session_state.simulation = simulation
        st.session_state.compiled_fingerprint = configuration_fingerprint(cfg)
        _clear_run_results()

        st.session_state.geant4_running = False
        st.session_state.geant4_stopped = False
        st.session_state.viewer_url = None
        st.session_state.build_success = True
        st.rerun()
    except Exception as exc:
        st.exception(exc)

from urllib.parse import urlencode


def request_simulation(sim,is_vis=False,beam_on=100,number_of_threads=75,cluster_nodes=2,cluster_chunks_per_node=1,random_seed=42):
    simulation_path = Path(sim.config_path)
    parts = simulation_path.parts
    index = parts.index("storage")
    storage_path = Path(*parts[index:])

    db,cursor=connect_db()
    
    try:
        exists,user=check_user_exist(cursor,st.session_state["user"][-2])
    finally:
        db.close()
    if not exists:
        st.error("User does not exit sign in first")
        st.stop()
    
    viewer_access_token=generate_viewer_access_token(user[-1])
    
    
    response = requests.post(
    f"{base_url}/run_simulation",
    json={"simulation_path": str(storage_path),"uuid":user[-1],
           "beam_on":beam_on,
           "number_of_threads":number_of_threads,
           "cluster_nodes":cluster_nodes,
           "cluster_chunks_per_node":cluster_chunks_per_node,
           "random_seed":random_seed
           
          },
    headers={
        "x-api-key":RUN_SIMULATION_API_KEY,
        "is-vis": "true" if is_vis else "false",
        
        "authorization":f"Bearer {viewer_access_token}"
    },
        timeout=None
    )
    return response,viewer_access_token

    
def _open_run_visualization(run):
    try:
        sim = st.session_state.simulation

        viewer_url = None

        with st.spinner("Running visualization histories..."):

            response,viewer_access_token=request_simulation(sim,is_vis=True)

            if response.status_code != 200:
                st.error(
                    f"Visualization failed: {response.status_code}"
                )
                st.write(response.text)
                return

            viewer_url = sim.show_vis(
                    bind_host="0.0.0.0",
                    port=5132,
                    env=env,
                    base="/viewer/"
                )

        _clear_run_results()    

        if viewer_url:
            param = urlencode({
                "user_uuid": st.session_state["user"][-1],
                "simulation_name": run["run_name"].strip()
            })

            user_view_url = f"{viewer_url}?{param}#token={viewer_access_token}"

            st.session_state.viewer_url = user_view_url


        else:
            st.session_state.viewer_url = None
            st.warning("No viewer URL was returned.")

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
    is_admin = st.session_state["user"][2].strip() == "admin"
    if not is_admin:
        if len(selected_nodes) != 2 or len(set(selected_nodes)) != 2:
            st.error("Regular users require exactly two compute nodes.")
            return

    if not selected_nodes:
        st.error("Select at least one compute node.")
        return

    try:
        simulation = _get_simulation_status()

        if simulation is not None:
            if (simulation["status"] or "").upper() in ("PENDING", "RUNNING"):
                st.warning("A simulation is already running for your account.")
                return
        remaining_seconds = _remaining_computation_seconds()
        # Slurm interprets bare integers as minutes, and rounds time limits
        # up to minute resolution. Round down to avoid exceeding this budget.
        remaining_minutes = remaining_seconds // 60
        if remaining_minutes < 1:
            st.warning("Less than one minute of computation quota remains.")
            return

        sim = st.session_state.simulation
        selected_beam_on = int(run["beam_on"])
        response,_=request_simulation(sim,is_vis=False,beam_on=selected_beam_on,number_of_threads=int(run["number_of_thread"]),cluster_nodes=len(selected_nodes),cluster_chunks_per_node=chunks_per_node,random_seed=int(run.get("random_seed", 42)))
        if not response.ok:
            st.error(response.json().get("detail", "Failed to launch Geant4 simulation."))
            return
        
        job_id = response.json().get("job_id")
        merge_id = response.json().get("merge_id")
        
        if not job_id:
            st.error("Failed to launch Geant4 simulation: no job ID returned.")
            return
        
    except Exception as exc:
        st.exception(exc)
        return

    st.session_state.geant4_running = True
    st.session_state.geant4_stopped = False
    _clear_run_results()

    st.rerun()


def _render_run_status():
    _get_progress_from_backend()
    if st.session_state.get("geant4_running", False):
        return
    if st.session_state.get("run_complete", False):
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
    run.setdefault("random_seed", 42)
    if st.session_state["user"][2].strip() != "admin":
        run["number_of_thread"] = 75

    page_header(
        "Build & run",
        "Compile creates config.json and the SpekPy source. "
        "Run executes the Geant4 backend through the roboaixrf package.",
    )

    _render_run_settings(run)
    st.divider()
    selected_nodes, chunks_per_node = _render_cluster_settings(run)
    st.divider()
    # Read the database before rendering the action buttons.
    try:
        simulation = _get_simulation_status()

        if simulation is not None and (simulation["status"] or "").upper() in ("PENDING","RUNNING"):
            running=True
        else:
            running=False
            
    except Exception:
        st.error("Could not verify simulation status. Try again shortly.")
        running = True
    st.session_state.geant4_running = running
    actions_disabled = running or not _simulation_is_current()
    c1, c2, c3 = st.columns(3)
    build_clicked = c1.button(
        "1. Build & compile", type="primary", disabled=running, width="stretch",
    )
    viewer_url = st.session_state.get("viewer_url")
    vis_clicked = False

    if viewer_url and not actions_disabled:
        c2.link_button("2. Open 3D viewer", viewer_url, width="stretch")
    else:
        vis_clicked = c2.button(
            "2. Generate visualization", disabled=actions_disabled, width="stretch",
        )
    run_clicked = c3.button(
        "3. Run Geant4", disabled=actions_disabled or not selected_nodes, width="stretch",
    )

    if st.session_state.pop("build_success", False):
        st.success("Configuration compiled.", width="stretch")
    if build_clicked:
        _build_run_configuration(cfg)
    if vis_clicked:
        _open_run_visualization(run)
        if st.session_state.get("viewer_url"):
            st.rerun()

    if run_clicked:
        _launch_geant4_run(run, selected_nodes, chunks_per_node)

    _render_run_status()
    st.divider()
    _render_generated_configuration()
