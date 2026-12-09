from __future__ import annotations
import pandas as pd
import io
import numpy as np
import plotly.graph_objects as go
import streamlit as st
import requests
from components.common import page_header
from builder import _get_simulation_status,generate_viewer_access_token
import json
import jwt
import secrets


FRONT_FASTAPI_URL=st.secrets["backend"]["front_fastapi_url"]
FRONT_FASTAPI_PORT=st.secrets["backend"]["front_fastapi_port"]

FRONT_FASTAPI_API_KEY=st.secrets["api_keys"]["FRONT_FASTAPI_API_KEY"]
NOISE_API_KEY=st.secrets["api_keys"]["NOISE_API_KEY"]


host = st.secrets["backend"]["host"]
port = st.secrets["backend"]["port"]
base_url = f"http://{host}:{port}"

def _spectrum_figure(
    energy,
    before,
    after,
    comparison_energy=None,
    comparison_counts=None,
    comparison_name="Uploaded spectrum",
):
    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=energy,
            y=before,
            mode="lines",
            name="Before detector noise",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=energy,
            y=after,
            mode="lines",
            name="After detector noise",
        )
    )

    if comparison_energy is not None and comparison_counts is not None:
        fig.add_trace(
            go.Scatter(
                x=comparison_energy,
                y=comparison_counts,
                mode="lines",
                name=comparison_name,
                line=dict(dash="dash"),
            )
        )

    fig.update_layout(
        template="plotly_dark",
        height=560,
        margin=dict(l=40, r=20, t=30, b=40),
        xaxis_title="Energy (keV)",
        yaxis_title="Counts",
        legend_title_text="Spectrum",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified",
    )

    return fig
def _read_comparison_spectrum(uploaded_file):
    uploaded_file.seek(0)

    df = pd.read_csv(
        io.BytesIO(uploaded_file.getvalue()),
        sep=r"[\s,;]+",
        engine="python",
        comment="#",
        header=None,
    )

    df = (
        df.dropna(axis=0, how="all")
        .dropna(axis=1, how="all")
    )

    if df.shape[1] < 2:
        raise ValueError(
            "Comparison spectrum must contain at least two columns: "
            "energy and counts."
        )
    df = df.iloc[:, :2].copy()

    df[0] = pd.to_numeric(df[0], errors="coerce")
    df[1] = pd.to_numeric(df[1], errors="coerce")

    df = df.dropna()

    if df.empty:
        raise ValueError(
            "No valid numerical energy/count data found in the uploaded file."
        )

    energy = df[0].to_numpy(dtype=float)
    counts = df[1].to_numpy(dtype=float)

    order = np.argsort(energy)

    return energy[order], counts[order]

def selected_expander(key, name, i):
    if st.session_state.get(key):
        st.session_state["latest_open"]=name
        st.session_state["simulation_id"]=i
    

@st.fragment(run_every="3s")
def _get_noise_progress():
    simulation=_get_simulation_status("NOISE")
    if simulation is None:
        return
    job_id = simulation["slurm_job_id"]
    status = (simulation["status"] or "PENDING").upper()

    with st.container(border=True):

        st.caption(
            f"Slurm job ID: {job_id} | {status}"
        )

        if status == "PENDING":

            st.info("Waiting for compute resources...")

        elif status == "RUNNING":

            st.status(
                "Applying detector noise...",
                state="running",
                expanded=False
            )

            st.caption(
                f"Node: {simulation['node_names']}"
            )

            st.caption(
                f"Elapsed time: "
                f"{simulation['total_elapsed_time'] or 0} seconds"
            )
        elif status == "COMPLETED":
            st.success("Detector noise applied successfully.")


    
def apply_detector_noise(noise):
        noise_file_name=st.text_input("Name of the noise file",width=300)

        with st.form("noise_form"):
            c1, c2, c3 = st.columns(3)
            current = c1.number_input(
                "Current (mA)",
                min_value=0.000001,
                value=float(noise["current_ma"]),
            )
            live_time = c2.number_input(
                "Live time (s)",
                min_value=0.000001,
                value=float(noise["live_time_s"]),
            )
            fwhm = c3.number_input(
                "FWHM (eV)",
                min_value=0.000001,
                value=float(noise["fwhm_ev"]),
            )

            c1, c2, c3 = st.columns(3)
            fwhm_energy = c1.number_input(
                "FWHM reference energy (keV)",
                min_value=0.000001,
                value=float(noise["fwhm_energy_kev"]),
            )
            pile_up = c2.number_input(
                "Pile-up window (µs)",
                min_value=0.0,
                value=float(noise["pile_up_window_us"]),
            )
            gain = c3.number_input(
                "Gain (keV/channel)",
                min_value=0.000001,
                value=float(noise["detector_gain_kev"]),
                format="%.6f",
            )

            c1, c2, c3 = st.columns(3)
            zero = c1.number_input(
                "Zero offset (keV)",
                value=float(noise["detector_zero_offset"]),
                format="%.6f",
            )
            fano = c2.number_input(
                "Fano factor",
                min_value=0.0,
                value=float(noise["fano_factor"]),
                format="%.6f",
            )
            pair_energy = c3.number_input(
                "Pair creation energy (eV)",
                min_value=0.000001,
                value=float(noise["pair_creation_energy_ev"]),
            )

            with st.expander("Advanced detector-noise settings"):
                c1, c2, c3 = st.columns(3)
                channels = c1.number_input(
                    "MCA channels",
                    min_value=1,
                    value=int(noise["mca_channels"]),
                    step=1,
                )
                chunk_size = c2.number_input(
                    "Chunk size",
                    min_value=1,
                    value=int(noise["chunk_size"]),
                    step=1000,
                )
                buckets = c3.number_input(
                    "Number of buckets",
                    min_value=1,
                    value=int(noise["number_of_buckets"]),
                    step=1,
                )

            submitted = st.form_submit_button(
                "Apply detector response",
                type="primary",
            )

        if submitted:
            st.session_state.noise_result = None
            noise.update(
                {
                    "current_ma": current,
                    "live_time_s": live_time,
                    "fwhm_ev": fwhm,
                    "fwhm_energy_kev": fwhm_energy,
                    "pile_up_window_us": pile_up,
                    "detector_gain_kev": gain,
                    "detector_zero_offset": zero,
                    "fano_factor": fano,
                    "pair_creation_energy_ev": pair_energy,
                    "mca_channels": int(channels),
                    "chunk_size": int(chunk_size),
                    "number_of_buckets": int(buckets),
                }
            )
            available_nodes = st.session_state.get("available_nodes") or []

            if len(available_nodes) > 1:

                try:
                        print(noise)
                        
                        noise.update({
                            "uuid":st.session_state["user"][-1],
                            "folder_name":st.session_state["latest_open"],
                            "file_name":noise_file_name,
                            "parent_simulation_id":st.session_state["simulation_id"]
                            
                        })
                        
                        with st.spinner("Applying detector response..."):
                            try:
                                    token=generate_viewer_access_token(st.session_state["user"][-1])

                                    response = requests.post(
                                        f"{base_url}/apply_detector_noise",
                                        json=noise,
                                        headers={
                                            "x-api-key":NOISE_API_KEY,
                                            "Authorization":f"Bearer {token}"
                                            
                                        },
                                        timeout=30
                                    )

                                    response.raise_for_status()

                                    st.session_state["noise_running"] = True

                                    st.rerun()

                            except requests.HTTPError:
                                    st.error(
                                        f"Submission failed: {response.json().get('detail', 'unknown error')}"
                                    )

                            except requests.RequestException as exc:
                                    st.error(f"Connection error: {exc}")
                                        
                        #st.session_state.noise_result = result
                except Exception as exc:
                    st.exception(exc)
            else:
                st.error(
                    "At least two available compute nodes are required "
                    "to apply the detector response."
                )
                return None
            
        _get_noise_progress()
def get_simulation_config(simulation_id):
    try:
        token=generate_viewer_access_token(st.session_state["user"][-1])
        
        response = requests.get(
            f"http://{FRONT_FASTAPI_URL}:{FRONT_FASTAPI_PORT}/get_simulation_config",
            headers={
                "x-api-key": FRONT_FASTAPI_API_KEY,
                "Authorization":f"Bearer {token}"
            },
            params={
                "simulation_id": simulation_id,
                "user_id": st.session_state["user"][0],
                "user_uuid":st.session_state["user"][-1]
            },
            timeout=10
        )

        if response.status_code != 200:
            st.error(response.text)
            return None

        return response.json()["config"]

    except Exception as e:
        st.error(str(e))
        return None
def request_noise_spectrum(noise_id):
    token=generate_viewer_access_token(st.session_state["user"][-1])

    response = requests.get(
        f"http://{FRONT_FASTAPI_URL}:{FRONT_FASTAPI_PORT}/get_noise_spectrum",
        headers={
            "x-api-key": FRONT_FASTAPI_API_KEY,
            "Authorization":f"Bearer {token}"
        },
        params={
            "user_id": st.session_state["user"][0],
            "noise_simulation_id": noise_id,
            "user_uuid":st.session_state["user"][-1]
        },
        timeout=10
    )

    if response.status_code != 200:
        st.error(response.text)
        return None

    return response.json()["spectrum"]
@st.dialog("XRF Spectrum", width="large")
def show_noise_spectrum(spectrum, file_name,comparison_energy,comparison_counts,comparison_file,noise_id):

    st.caption(file_name)

    fig = _spectrum_figure(
        energy=spectrum["final_energy_centers"],
        before=spectrum["scaled_count"],
        after=spectrum["final_count"],
        comparison_energy=comparison_energy,
        comparison_counts=comparison_counts,
        comparison_name=(
            comparison_file.name
            if comparison_file is not None
            else "Experimental spectrum"
        )
    )
    scale = st.segmented_control(
        "Y-axis scale",
        options=["Linear", "Logarithmic"],
        default="Linear",
        key=f"spectrum_scale_{noise_id}"
    )

    fig.update_yaxes(
        type="log" if scale == "Logarithmic" else "linear"
    )

    st.plotly_chart(fig, width="stretch")

    df = pd.DataFrame({
        "energy_kev": spectrum["final_energy_centers"],
        "before_noise": spectrum["scaled_count"],
        "after_noise": spectrum["final_count"]
    })

    st.download_button(
        label="Download spectrum",
        data=df.to_csv(index=False),
        file_name=f"{file_name}.csv",
        mime="text/csv",
        icon=":material/download:",
        on_click="ignore",
        key=f"download_spectrum_{noise_id}"
    )
import pandas as pd
import numpy as np


@st.dialog("Simulation Configuration", width="large")
def show_config(config, file_name, simulation_id):

    st.caption(file_name)

    with st.container(height=500, border=False):
        st.json(config, expanded=2)

    st.download_button(
        label="Download config.json",
        data=json.dumps(config, indent=4),
        file_name="config.json",
        mime="application/json",
        key=f"download_config_{simulation_id}",
        on_click="ignore"
    )

def request_complted_file(
    job_type,
    parent_simulation_id=None
):
    token=generate_viewer_access_token(st.session_state["user"][-1])
    return requests.get(
        f"http://{FRONT_FASTAPI_URL}:{FRONT_FASTAPI_PORT}/get_completed_simulations",
        headers={
            "x-api-key": FRONT_FASTAPI_API_KEY,
            "Authorization":f"Bearer {token}"
        },
        params={
            "user_id": st.session_state["user"][0],
             "user_uuid":st.session_state["user"][-1],
            "job_type": job_type,
            "parent_simulation_id": parent_simulation_id
        },
        timeout=10
    )
def request_noise_config(simulation_id):
    token=generate_viewer_access_token(st.session_state["user"][-1])

    response = requests.get(
        f"http://{FRONT_FASTAPI_URL}:{FRONT_FASTAPI_PORT}/get_noise_config",
        headers={
            "x-api-key": FRONT_FASTAPI_API_KEY,
            "Authorization":f"Bearer {token}"
        },
        params={
            "user_id": st.session_state["user"][0],
            "user_uuid":st.session_state["user"][-1],
            "simulation_id": simulation_id
        },
        timeout=10
    )

    if response.status_code != 200:
        st.error(response.text)
        return None

    return response.json()["config"]
def selected_noise_expander(key, noise_id, file_name):
    if st.session_state.get(key):
        st.session_state["selected_noise_id"] = noise_id
        st.session_state["selected_noise_file"] = file_name
def render_saved_results(comparison_counts,comparison_energy,comparison_file):
    

    parent_id = st.session_state.get("simulation_id")

    if parent_id is None:
        st.info("Please select a simulation.")
        return

    response = request_complted_file("NOISE", parent_id)

    if response.status_code != 200:
        st.error(response.text)
        return

    noise_files = response.json()["completed_files"]

    if not noise_files:
        st.info("No saved noise results.")
        return

    for f in noise_files:

        file_name = f["file_name"]
        noise_id = f["simulation_id"]

        noise_key = f"noise_expander_{noise_id}"

        with st.expander(
            f":material/graphic_eq: {file_name}",
            key=noise_key,
            on_change=lambda k=noise_key, i=noise_id, n=file_name:
                selected_noise_expander(k, i, n)
        ):
            col1, col2 = st.columns(2)

            with col1:
                if st.button(
                    "View configuration",
                    key=f"noise_config_{noise_id}",
                    icon=":material/settings:"
                ):
                    config = request_noise_config(noise_id)

                    if config is not None:
                        show_config(config, file_name, noise_id)

            with col2:
                if st.button("Plot spectrum",key=f"noise_plot_{noise_id}",icon=":material/monitoring:"):
                    spectrum = request_noise_spectrum(noise_id)

                    if spectrum is not None:
                        show_noise_spectrum(
                            spectrum=spectrum,
                            file_name=file_name,
                            comparison_energy=comparison_energy,
                            comparison_counts=comparison_counts,
                            comparison_file=comparison_file,
                            noise_id=noise_id
                        )

def render_results_page():
    cfg = st.session_state.ui_config
    noise = cfg["noise"]

    page_header(
        "Detector response",
        "Scale the completed Geant4 response to a physical acquisition and apply detector broadening / pile-up.",
    )

    
    response=request_complted_file("SIMULATION")
    if response.status_code!=200:
        st.error(f"Get error while retriving file {response.text}")
        
        return
    files = response.json()["completed_files"]
    st.subheader("Completed simulations")
    with st.container(height=400,border=True):
        for f in files:
            file_name=f["file_name"]
            simulation_id=f["simulation_id"]
            expander_key=f"simulation_folder_{simulation_id}"
            expander=st.expander(
                f"📁 {file_name}",
                key=expander_key,
                on_change=lambda k=expander_key, n=file_name, i=simulation_id: selected_expander(k, n, i),
            )
            with expander:
                if st.button("show config.json",key=f"simulation_config_{simulation_id}"):
                    config=get_simulation_config(simulation_id)
                    
                    if config is not None:
                        show_config(config, file_name, simulation_id)
        
        latest_selected_simulation=st.session_state.get("latest_open")
        if latest_selected_simulation and st.session_state.get("simulation_id") is not None:
            selected_simulation_id = int(st.session_state["simulation_id"])
            st.markdown(f"""
            <style>
            .st-key-simulation_folder_{selected_simulation_id} details[open] {{
                border: 1px solid #22c55e;
                background-color: rgba(34, 197, 94, 0.08);
            }}

            .st-key-simulation_folder_{selected_simulation_id} details[open] summary {{
                background-color: rgba(34, 197, 94, 0.15);
                color: #22c55e;
            }}
            </style>
            """, unsafe_allow_html=True)
            
    st.divider()
    st.subheader("Noise ")
    if latest_selected_simulation is None:
        st.error("Please selecte a folder to apply noise")
    else:
    
        st.success(f"selected Folder {latest_selected_simulation}")
    
    comparison_file = st.file_uploader(
            label="Upload a spectrum to compare",
            type=["csv", "txt", "dat"],
            key="comparison_spectrum_upload",
            help="The first column should contain energy in keV and the second column counts.",
        )

    comparison_energy = None
    comparison_counts = None

    if comparison_file is not None:
        try:
            comparison_energy, comparison_counts = (
                _read_comparison_spectrum(comparison_file)
            )
            print(comparison_energy, comparison_counts)
            st.success(f"Loaded {comparison_file.name}")

        except Exception as e:
            st.error(f"Failed to read spectrum: {e}")
    tab1,tab2=st.tabs(
        ["Saved results",
         "Apply detector noise"]
    )
   
    with tab1:
        render_saved_results(comparison_counts,comparison_energy,comparison_file)
    with tab2:
        apply_detector_noise(noise)
        


    
    # c1, c2, c3, c4 = st.columns(4)
    # c1.metric("Beam-on", f"{sim.beam_on:,}")
    # c2.metric("Exposure", f"{sim.last_mas:,.3f} mAs" if sim.last_mas is not None else "—")
    # c3.metric(
    #     "Incident photons",
    #     f"{sim.last_incident_photons:,.3e}"
    #     if sim.last_incident_photons is not None
    #     else "—",
    # )
    # c4.metric("Total counts", f"{np.sum(final_count):,.0f}")

    # st.subheader("Spectrum comparison")

    # comparison_file = st.file_uploader(
    #     "Upload a spectrum to compare",
    #     type=["csv", "txt", "dat"],
    #     key="comparison_spectrum_upload",
    #     help="The first column should contain energy in keV and the second column counts.",
    # )

    # comparison_energy = None
    # comparison_counts = None
    # comparison_name = "Uploaded spectrum"

    # if comparison_file is not None:
    #     try:
    #         comparison_energy, comparison_counts = _read_comparison_spectrum(
    #             comparison_file
    #         )

    #         comparison_name = comparison_file.name

    #         st.success(
    #             f"Loaded comparison spectrum: "
    #             f"{len(comparison_energy):,} points"
    #         )

    #     except Exception as exc:
    #         st.error(f"Could not read comparison spectrum: {exc}")

    # normalize_comparison = st.checkbox(
    #     "Scale uploaded spectrum to simulation",
    #     value=False,
    #     help="Scales the uploaded spectrum so its maximum matches the simulated spectrum.",
    # )

    # if (
    #     normalize_comparison
    #     and comparison_counts is not None
    #     and np.max(comparison_counts) > 0
    #     and np.max(final_count) > 0
    # ):
    #     comparison_counts = (
    #         comparison_counts
    #         / np.max(comparison_counts)
    #         * np.max(final_count)
    #     )
    # st.plotly_chart(
    #     _spectrum_figure(
    #         final_energy_centers,
    #         scaled_count,
    #         final_count,
    #         comparison_energy=comparison_energy,
    #         comparison_counts=comparison_counts,
    #         comparison_name=comparison_name,
    #     ),
    #     use_container_width=True,
    # )

    # csv = "energy_kev,before_noise,after_noise\n" + "\n".join(
    #     f"{float(e)},{float(b)},{float(a)}"
    #     for e, b, a in zip(final_energy_centers, scaled_count, final_count)
    # )
    # st.download_button(
    #     "Download spectrum CSV",
    #     data=csv,
    #     file_name="xrf_spectrum.csv",
    #     mime="text/csv",
    # )

    # with st.expander("Yield statistics"):
    #     st.write(
    #         {
    #             "spectrum_yield_avg": float(spectrum_yield_avg),
    #             "spectrum_se": float(spectrum_se),
    #         }
    #     )
