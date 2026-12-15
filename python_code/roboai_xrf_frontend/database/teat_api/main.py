import requests
import secrets 
import jwt
import sqlite3
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import numpy as np
import jwt
import hashlib
import secrets
import requests
FINLAND_TZ = ZoneInfo("Europe/Helsinki")
DATABASE_PATH = Path(__file__).resolve().parent / "roboai_xrf.db"

JWT_API_KEY="6624fdafeb7ae92373a672348505fb268516eb778293e0b99d3c919846045782fb09b170f6b4e6ea70915e1d5c5a726fa544015b3f5e1c83d6375fab1cf370e218fcdcd69f50c3fa5e79d45b01c798e675818574a2d5355a03f6e5c02b9f7ebb6d70a57bc396a2fe818f83bb67979e61e3dc94a4010586aa915b7f6e934bb55f"

FRONT_FASTAPI_API_KEY="f25fc43d1c1027755acd9f39e0339b981bb63c06345e6251feb5adc31038f829a5558013b0217bb5252ba930d902e448b97d204ae1c38f6f9e3ec068018ade2c54946ac097531e32aec58f7f856ffca67efe0368091a5f0ce5239459b7014598c8818805c812fbc18dea3e0d8d44f24907d9badf3aa2004af52e79262776c865"

def finland_now():
    return datetime.now(FINLAND_TZ)


def generate_viewer_access_token(user_uuid: str) -> str:
    return jwt.encode(
        {
            "user_uuid": user_uuid,
            "exp":finland_now()+timedelta(minutes=5)
            
        },
        key=JWT_API_KEY,
        algorithm="HS256"
    )


uuid="808edbec835245dbac5f44783daffd74"

from roboaixrf import (
    Collimator,
    Composition,
    Detector,
    Filter,
    Geometry,
    Housing,
    Internal_mask,
    Material,
    Placement,
    RoboAiXrfSimulation,
    Sample,
    TubePlacement,
    TubeWindow,
    XRayTube,
    XRFConfigure,
)


TUBE_CURRENT_MA = 1.0


def build_geometry():
    world = XRFConfigure(
        world_material=Material.geant4("G4_AIR"),
        world_size_x_mm=400.0,
        world_size_y_mm=400.0,
        world_size_z_mm=400.0,
    )

    # Mass fractions sum to one; density is an illustrative material input.
    brass = Material.custom_mat(
        material_name="ExampleBrass",
        density_g_cm3=8.5,
        compositions=[
            Composition(element="Cu", mass_fraction=0.70),
            Composition(element="Zn", mass_fraction=0.29),
            Composition(element="Sn", mass_fraction=0.01),
        ],
    )
    sample = Sample(
        name="sample",
        geometry=Geometry.rectangular(
            width_mm=15.0,
            height_mm=15.0,
            thickness_mm=1.0,
        ),
        material=brass,
    )
    world.add(sample)

    tube = XRayTube.create(
        name="xrftube",
        current_ma=TUBE_CURRENT_MA,
        voltage_kv=50.0,
        anode_angle_deg=15.0,
        anode_symbol="W",
        focal_spot_diameter_mm=0.05,
        tube_collimator_radius_mm=0.25,
        tube_window_to_virtual_collimator_distance_mm=100.0,
        tube_placement=TubePlacement(
            focal_spot_to_sample_distance_mm=150.0,
            tube_window_to_sample_distance_mm=140.0,
            elevation_deg=90.0,
            azimuth_deg=90.0,
        ),
    )
    tube.set_window(
        TubeWindow(
            name="tube_window",
            material=Material.geant4("G4_Be"),
            thickness_mm=0.01,
        )
    )

    # These represent separate layers, so no layer is filtered twice.
    tube.add_filter_spekpy({"element": "Al", "thickness_mm": 0.25})
    tube.add_filter_geant4(
        Filter(
            name="tube_Cu_filter",
            geometry=Geometry.circular(radius_mm=5.0, thickness_mm=0.025),
            material=Material.geant4("G4_Cu"),
            placement=Placement.in_front_of_tube_window(distance_mm=5.0),
        )
    )
    tube.add_filter_geant4(
        Filter(
            name="tube_Al_filter",
            geometry=Geometry.rectangular(
                width_mm=10.0,
                height_mm=10.0,
                thickness_mm=0.10,
            ),
            material=Material.geant4("G4_Al"),
            placement=Placement.in_front_of_tube_window(distance_mm=8.0),
        )
    )
    world.add(tube)

    detector = Detector(
        name="detector",
        geometry=Geometry.circular(radius_mm=4.0, thickness_mm=1.0),
        material=Material.geant4("G4_Si"),
        placement=Placement.face_sample(
            distance_mm=30.0,
            elevation_deg=90.0,
            azimuth_deg=45.0,
        ),
    )
    detector.add_housing(
        Housing.create(
            name="detector_housing",
            geometry=Geometry.detector_housing_circular_aperture(
                aperture_radius_mm=4.5,
                detector_clearance_mm=2.0,
                housing_wall_thickness_mm=1.0,
                cavity_wall_thickness_mm=0.5,
            ),
            housing_material=Material.geant4("G4_Al"),
            cavity_material=Material.geant4("G4_W"),
            inner_cavity_medium_material=Material.geant4("G4_Galactic"),
            window_material=Material.geant4("G4_Be"),
            window_thickness_mm=0.01,
        )
    )

    # Each mask sits within the clearance in front of the active detector.
    for element, thickness_mm, distance_mm in (
        ("Ti", 0.025, 0.15),
        ("Al", 0.075, 0.40),
        ("W", 0.10, 0.70),
    ):
        detector.add_internal_mask(
            Internal_mask(
                name=f"detector_{element}_mask",
                geometry=Geometry.circular_aperture(
                    aperture_radius_mm=3.1,
                    outer_radius_mm=4.0,
                    length_mm=thickness_mm,
                ),
                material=Material.geant4(f"G4_{element}"),
                placement=Placement.in_front_detector(distance_mm=distance_mm),
            )
        )

    # External components are spaced beyond the housing front.
    detector.add_filter(
        Filter(
            name="detector_Al_filter",
            geometry=Geometry.circular(radius_mm=5.0, thickness_mm=0.025),
            material=Material.geant4("G4_Al"),
            placement=Placement.in_front_detector(distance_mm=6.0),
        )
    )
    detector.add_collimator(
        collimator=Collimator(
            name="detector_circular_collimator",
            geometry=Geometry.circular_aperture(
                aperture_radius_mm=3.0,
                outer_radius_mm=5.0,
                length_mm=1.0,
            ),
            material=Material.geant4("G4_W"),
            placement=Placement.in_front_detector(distance_mm=8.0),
        )
    )
    detector.add_collimator(
        collimator=Collimator(
            name="detector_rectangular_collimator",
            geometry=Geometry.rectangular_aperture(
                aperture_width_mm=5.0,
                aperture_height_mm=5.0,
                outer_width_mm=10.0,
                outer_height_mm=10.0,
                length_mm=0.75,
            ),
            material=Material.custom_mat(
                material_name="ExampleCuW",
                density_g_cm3=1.0 / (0.50 / 8.96 + 0.50 / 19.30),
                compositions=[
                    Composition(element="Cu", mass_fraction=0.50),
                    Composition(element="W", mass_fraction=0.50),
                ],
            ),
            placement=Placement.in_front_detector(distance_mm=11.0),
        )
    )
    world.add(detector)
    return world



from pydantic import validate_call
import json
from pathlib import Path
@validate_call
def write_json(config:XRFConfigure,path:str|Path):
    
    data={
        "world":{
            "world_material":config.world_material.to_dict(),
            "world_size_x_mm":config.world_size_x_mm,
            "world_size_y_mm":config.world_size_y_mm,
            "world_size_z_mm":config.world_size_z_mm
            
        },
        

        "xray_tube":config.xray_tube.to_dict(),
        "sample":config.sample.to_dict(),
        "detector":config.detector.to_dict(),
        "physics":config.physics.model_dump()
    }
    with open(path,"w") as file:
        json.dump(data,file,indent=2)
        
    return data
    
    
    
        
# Keep your existing roboaixrf imports and build_geometry() above this block.
"""Live integration tests for the XRF frontend FastAPI.

Run against a development backend, never a production service.
Use --config config.json or keep your existing roboaixrf imports and
build_geometry() above this file's contents in your existing main.py.
Optional: set MNODE_API_KEY, FRONT_FASTAPI_API_KEY, JWT_API_KEY for internal
read and SDK-token checks. --callbacks-only requires a disposable database
and stopped Slurm monitor; it writes synthetic job records, without Slurm.
"""

import argparse
import copy
import json
import math
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

BASE_URL = os.getenv("XRF_TEST_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
FRONTEND_URL = os.getenv("XRF_TEST_ORIGIN", "http://localhost:3000")
POLL_INTERVAL = 3
MONITOR_TIMEOUT = 1800
BEAM_ON = 10_000_000
RUN_ID = uuid.uuid4().hex[:8]
PASSED = []
SKIPPED = []
SUBMITTED = []
SESSIONS = []


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def passed(message):
    PASSED.append(message)
    print(f"PASS: {message}", flush=True)


def skipped(message):
    SKIPPED.append(message)
    print(f"SKIP: {message}", flush=True)


def section(message):
    print(f"\n{'=' * 60}\n{message}\n{'=' * 60}", flush=True)


def expect(response, expected=200):
    allowed = (expected,) if isinstance(expected, int) else expected
    require(response.status_code in allowed,
            f"{response.request.method} {response.request.path_url.split('?')[0]}: "
            f"expected {allowed}, got {response.status_code}. "
            f"Response: {response.text[:600] if '/api_token' not in response.request.path_url else '[redacted]'}")
    return response


def call(session, method, path, expected=200, timeout=30, **kwargs):
    response = session.request(method, BASE_URL + path, timeout=timeout, **kwargs)
    return expect(response, expected)


def new_session():
    session = requests.Session()
    session.headers.update({"Origin": FRONTEND_URL, "Accept": "application/json"})
    SESSIONS.append(session)
    return session


def guest():
    session = new_session()
    user = call(session, "POST", "/auth/session").json()["user"]
    require("roboai_xrf_session" in session.cookies, "Missing session cookie")
    again = call(session, "POST", "/auth/session").json()["user"]
    require((again["id"], again["uuid"]) == (user["id"], user["uuid"]), "Session reuse failed")
    passed(f"Guest authentication and cookie reuse: user {user['id']}")
    return session, user


def build_config(config):
    return {
        "world": {
            "world_material": config.world_material.to_dict(),
            "world_size_x_mm": config.world_size_x_mm,
            "world_size_y_mm": config.world_size_y_mm,
            "world_size_z_mm": config.world_size_z_mm,
        },
        "xray_tube": config.xray_tube.to_dict(),
        "sample": config.sample.to_dict(),
        "detector": config.detector.to_dict(),
        "physics": config.physics.model_dump(),
    }


def load_config(path):
    if path:
        with Path(path).open(encoding="utf-8") as file:
            config = json.load(file)
    elif callable(globals().get("build_geometry")):
        config = build_config(build_geometry())
    else:
        raise SystemExit("Use --config /path/to/config.json or keep your existing build_geometry() above this script.")
    require(isinstance(config, dict), "Configuration must be a JSON object")
    require({"world", "xray_tube", "sample", "detector", "physics"} <= config.keys(), "Incomplete configuration")
    return config


def sim_payload(config, name, beam_on=BEAM_ON):
    return {"simulation_name": name, "config": config, "beam_on": beam_on,
            "cluster_node": 2, "number_of_threads": 10,
            "cluster_chunks_per_node": 5, "random_seed": 42}


def vis_payload(config, name):
    return {"simulation_name": name, "config": config, "random_seed": 42}


def noise_payload(parent, name, current=0.1):
    return {"parent_simulation_id": parent, "file_name": name, "current_ma": current,
            "live_time_s": 10.0, "fwhm_ev": 140.0, "fwhm_energy_kev": 5.9,
            "pile_up_window_us": 0.1, "detector_gain_kev": 0.025,
            "detector_zero_offset": 0.0, "fano_factor": 0.115,
            "pair_creation_energy_ev": 3.6, "mca_channels": 2048,
            "chunk_size": 50000, "number_of_buckets": 64}


def submit(session, user, kind, payload, expected=200):
    path = {"SIMULATION": "/run_simulation", "VIS": "/run_visualization",
            "NOISE": "/apply_detector_noise"}[kind]
    response = session.post(BASE_URL + path, json=payload, timeout=120)
    # Track accepted jobs even when a rejection test unexpectedly succeeds.
    if response.ok:
        data = response.json()
        if isinstance(data, dict) and data.get("job_id") is not None:
            job = {"session": session, "user": user, "kind": kind,
                   "job_id": int(data["job_id"]), "merge_id": data.get("merge_id"),
                   "submission": data, "payload": payload}
            SUBMITTED.append(job)
    expect(response, expected)
    if expected != 200:
        passed(f"{kind} submission rejected ({expected}) for user {user['id']}")
        return None
    require(data["status"] == "submitted", "Wrong submission status")
    require(job["job_id"] > 0, "Invalid Slurm job ID")
    if kind == "SIMULATION":
        require(int(job["merge_id"]) > 0, "Missing merge job")
    elif kind == "VIS":
        require(job["merge_id"] is None, "VIS must not have a merge job")
    else:
        require(int(data["simulation_id"]) > 0 and data["file_name"] == payload["file_name"], "Invalid noise submission")
    passed(f"{kind} submitted: user {user['id']}, job {job['job_id']}")
    return job


def progress(session, user, kind):
    data = call(session, "GET", "/get_current_simulation", params={"job_type": kind}).json()
    require(isinstance(data["active"], bool), "active must be boolean")
    if not data["active"]:
        require(data["simulation"] is None, "Inactive response must contain simulation=null")
        return None
    item = data["simulation"]
    require(item["user_id"] == user["id"], "Foreign active simulation exposed")
    require(item["job_type"] == kind, "Wrong active job type")
    p = item["completed_percentage"]
    require(isinstance(p, (float, int)) and not isinstance(p, bool) and math.isfinite(p) and 0 <= p <= 1,
            f"Invalid completed_percentage: {p}")
    return item


def job_progress(job):
    item = progress(job["session"], job["user"], job["kind"])
    if item is not None:
        require(int(item["slurm_job_id"]) == job["job_id"], "Wrong active Slurm job")
        job["observed"] = item
        print(f"  {job['kind']} {job['job_id']}: {item['status']} / "
              f"{item['merge_status']} | {item['completed_percentage']:.1%}", flush=True)
    return item


def monitor(jobs, timeout=MONITOR_TIMEOUT):
    pending = list(jobs)
    deadline = time.monotonic() + timeout
    while pending and time.monotonic() < deadline:
        remaining = []
        for job in pending:
            if job_progress(job) is None:
                passed(f"Job {job['job_id']} left active monitoring (terminal outcome checked separately)")
            else:
                remaining.append(job)
        pending = remaining
        if pending:
            time.sleep(POLL_INTERVAL)
    require(not pending, f"Monitoring timed out for {[j['job_id'] for j in pending]}")


def quota(session, user):
    day = datetime.now(ZoneInfo("Europe/Helsinki")).date()
    data = call(session, "GET", "/get_quota").json()
    require(data["user_id"] == user["id"] and data["role"] == user["role"], "Quota owner/role mismatch")
    for key in ("limit_seconds", "used_seconds", "remaining_seconds"):
        require(type(data[key]) is int and data[key] >= 0, f"Invalid {key}")
    require(data["limit_seconds"] > 0, "Quota limit must be positive")
    require(data["remaining_seconds"] == max(0, data["limit_seconds"] - data["used_seconds"]), "Quota arithmetic mismatch")
    print(f"  User {user['id']}: {data['used_seconds']} / {data['limit_seconds']} s")
    return day, data


def completed(session, expected_jobs, foreign_jobs=()):
    items = call(session, "GET", "/get_completed_simulations", timeout=90).json()["completed_files"]
    require(isinstance(items, list), "completed_files must be a list")
    ids = [int(item["slurm_job_id"]) for item in items]
    require(len(ids) == len(set(ids)), "Duplicate completed simulation")
    require(set(ids) == {job["job_id"] for job in expected_jobs}, f"Wrong completed jobs: {ids}")
    require(not set(ids).intersection(job["job_id"] for job in foreign_jobs), "Foreign completed job exposed")
    database_ids = [int(item["simulation_id"]) for item in items]
    require(database_ids == sorted(database_ids, reverse=True), "Completed list order must be newest database ID first")
    for job in expected_jobs:
        item = next(x for x in items if int(x["slurm_job_id"]) == job["job_id"])
        require(item["status"] == "COMPLETED" and item["job_type"] == "SIMULATION", "Non-completed or non-SIMULATION row")
        require(item["file_name"] == job["payload"]["simulation_name"], "Wrong simulation name")
        require(item["beam_on"] == job["payload"]["beam_on"], "Wrong beam_on")
        require(item["parent_simulation_id"] is None, "Parent simulation must not have a parent ID")
        require(item["total_elapsed_time"] >= 0, "Negative elapsed time")
        require("file_path" not in item, "Internal storage path exposed")
        config = item.get("config")
        require(isinstance(config, dict), "Missing configuration from Mnode")
        require({"world", "xray_tube", "sample", "detector", "physics"} <= config.keys(), "Incomplete Mnode config")
        for dimension in ("world_size_x_mm", "world_size_y_mm", "world_size_z_mm"):
            require(math.isclose(float(config["world"][dimension]), float(job["payload"]["config"]["world"][dimension]), rel_tol=1e-8),
                    f"Wrong config attached to simulation {item['simulation_id']}: {dimension}")
        job["database_id"] = int(item["simulation_id"])
    passed(f"Completed simulations, config mapping, and isolation: {ids}")
    return items


def visualization(job):
    data = call(job["session"], "GET", f"/get_visualization/{job['job_id']}", timeout=90).json()
    require(isinstance(data["geometry"]["world"], dict), "Invalid world")
    require(isinstance(data["geometry"]["volumes"], list) and data["geometry"]["volumes"], "No geometry volumes")
    require(isinstance(data["tracks"]["tracks"], list), "Invalid tracks")
    passed(f"Visualization geometry and tracks: {job['job_id']}")


def spectra(session, parent, expected_noise):
    data = call(session, "GET", f"/get_simulation_result/{parent}", timeout=90).json()
    items = data["spectra"]
    require(isinstance(items, list), "spectra must be a list")
    names = [item["file_name"] for item in items]
    require(len(names) == len(set(names)), "Duplicate noise spectrum names")
    require(set(names) == {job["payload"]["file_name"] for job in expected_noise}, f"Incorrect spectra: {names}")
    fields = {"final_count", "final_energy_centers", "scaled_count", "average_channel_wise_yield",
              "se_channel_wise_yield", "spectrum_yield_avg", "spectrum_se"}
    for job in expected_noise:
        payload = job["payload"]
        item = next(x for x in items if x["file_name"] == payload["file_name"])
        spectrum, config = item["spectrum"], item["config"]
        require(fields <= spectrum.keys(), "Missing spectrum fields")
        require("file_path" not in item, "Internal noise path exposed")
        counts, energies = spectrum["final_count"], spectrum["final_energy_centers"]
        require(isinstance(counts, list) and isinstance(energies, list), "Spectrum arrays must be lists")
        require(len(counts) == len(energies) == payload["mca_channels"], "MCA channel length mismatch")
        require(all(isinstance(x, (int, float)) and math.isfinite(x) and x >= 0 for x in counts), "Invalid count values")
        require(all(isinstance(x, (int, float)) and math.isfinite(x) for x in energies), "Invalid energy values")
        require(all(b > a for a, b in zip(energies, energies[1:])), "Energy centers not increasing")
        aliases = {"current_ma": "current", "live_time_s": "live_time", "fwhm_ev": "fwhm"}
        for key, value in payload.items():
            if key in ("parent_simulation_id", "file_name"):
                continue
            actual = config[aliases.get(key, key)]
            require(math.isclose(float(actual), float(value), rel_tol=1e-8, abs_tol=1e-10), f"Noise config mismatch: {key}")
    passed(f"Parent {parent}: {len(items)} completed spectra with correct names, config and array dimensions")
    return items


def stop(job):
    data = call(job["session"], "POST", f"/stop_simulation/{job['job_id']}").json()
    require(int(data["job_id"]) == job["job_id"], "Wrong cancelled job ID")
    require(data["status"] in ("Stopped", "cancellation_requested"), "Unexpected stop response")
    if job["merge_id"] is not None:
        require(int(data["merge_id"]) == int(job["merge_id"]), "Wrong cancelled merge ID")
    passed(f"Owner cancellation accepted: {job['job_id']}")


def registration(user, job_id, kind="SIMULATION", parent=None):
    return {"user_id": user["id"], "user_uuid": user["uuid"], "slurm_job_id": job_id,
            "merge_job_id": None, "merge_status": None, "job_type": kind,
            "simulation_status": "PENDING", "submitted_at": int(time.time()),
            "beam_on": 100, "cpus": 1, "n_nodes": 1, "node_names": "",
            "random_seed": 42, "file_path": f"storage/{user['uuid']}/callback_test_{job_id}",
            "shards_count": 1, "partition": "debug", "parent_simulation_id": parent}


def status_payload(status, elapsed):
    return {"status": status, "simulation_status": status, "merge_status": None,
            "node_names": [], "n_nodes": 1, "total_elapsed_time": elapsed,
            "simulation_elapsed_time": elapsed, "merging_elapsed_time": 0,
            "simulation_started_at": None, "simulation_finished_at": None,
            "merging_started_at": None, "merging_finished_at": None}


def noise_registration(sim_id, name):
    data = noise_payload(1, name)
    data.pop("parent_simulation_id")
    return {"simulation_id": sim_id, **data}


def internal_headers(user, key_name="MNODE_API_KEY"):
    import jwt  # PyJWT, already used in the backend
    token = jwt.encode({"user_uuid": user["uuid"], "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                       os.environ["JWT_API_KEY"], algorithm="HS256")
    return {"x-api-key": os.environ[key_name], "authorization": f"Bearer {token}"}


def internal_rejections(session, user):
    paths = [
        ("POST", "/submit_simulation", registration(user, 2_000_000_000)),
        ("GET", f"/get_simulation/1/{user['uuid']}", None),
        ("GET", "/get_active_simulations", None),
        ("POST", "/update_simulation_status", {"2000000000": status_payload("COMPLETED", 0)}),
        ("POST", "/insert_noise_parameters", noise_registration(2_000_000_000, "unauthorized")),
        ("POST", "/update_simulation_reason", {"slurm_job_id": 2_000_000_000, "status": "FAILED", "reason": "unauthorized test"}),
        ("POST", "/api_token", {"user_uuid": user["uuid"], "api_key_name": "test-denied", "expires_day": 30}),
    ]
    for method, path, body in paths:
        for headers in ({}, {"x-api-key": "invalid-test-key", "authorization": "Bearer invalid-test-token"}):
            call(session, method, path, expected=(401, 403), headers=headers, **({"json": body} if body is not None else {}))
        passed(f"Internal route rejects missing/invalid credentials: {method} {path.split('/')[1]}")


def internal_reads(a, ua, ub, job_a, job_b):
    if not all(os.getenv(key) for key in ("MNODE_API_KEY", "JWT_API_KEY")):
        skipped("Positive internal reads and terminal cancellation state: set MNODE_API_KEY and JWT_API_KEY")
        return
    headers = internal_headers(ua)
    item = call(a, "GET", f"/get_simulation/{job_a['job_id']}/{ua['uuid']}", headers=headers).json()
    require(item["user_id"] == ua["id"] and int(item["id"]) == job_a["database_id"], "Internal simulation lookup mismatch")
    require(item["status"] == "COMPLETED", "Internal status mismatch")
    call(a, "GET", f"/get_simulation/{job_b['job_id']}/{ua['uuid']}", expected=404, headers=headers)
    call(a, "GET", f"/get_simulation/{job_b['job_id']}/{ub['uuid']}", expected=(401, 403), headers=headers)
    rows = call(a, "GET", "/get_active_simulations", headers=headers).json()
    require(isinstance(rows, list), "Invalid internal active jobs response")
    require(not {int(x["slurm_job_id"]) for x in rows}.intersection(j["job_id"] for j in SUBMITTED), "Test jobs still active")
    passed("Internal lookup, JWT ownership, and active jobs")


def sdk_test(user):
    if not all(os.getenv(key) for key in ("FRONT_FASTAPI_API_KEY", "JWT_API_KEY")):
        skipped("Positive SDK-token issuance and authentication: set FRONT_FASTAPI_API_KEY and JWT_API_KEY")
        return
    session = new_session()
    data = call(session, "POST", "/api_token", headers=internal_headers(user, "FRONT_FASTAPI_API_KEY"),
                json={"user_uuid": user["uuid"], "api_key_name": f"test-{RUN_ID}", "expires_day": 30}).json()
    token = data["api_token"]
    require(isinstance(token, str) and len(token) > 10, "Invalid SDK token")
    # Assumes the SDK uses Authorization: Bearer <token>; adjust if auth.py differs.
    session.headers["Authorization"] = f"Bearer {token}"
    quota(session, user)
    session.headers["Authorization"] = "Bearer invalid-test-token"
    call(session, "GET", "/get_quota", expected=(401, 403))
    passed("SDK token issued, accepted without cookie, invalid token rejected")


def public_rejections(a, ua, anonymous, config):
    # Use valid request bodies to exercise authentication, not Pydantic errors.
    unauthenticated = [
        ("POST", "/run_simulation", sim_payload(config, f"noauth-{RUN_ID}")),
        ("POST", "/run_visualization", vis_payload(config, f"noauth-{RUN_ID}")),
        ("POST", "/apply_detector_noise", noise_payload(1, f"noauth-{RUN_ID}")),
        ("GET", "/get_current_simulation", None),
        ("GET", "/get_visualization/1", None),
        ("POST", "/stop_simulation/0", None),
        ("GET", "/get_completed_simulations", None),
        ("GET", "/get_simulation_result/1", None),
        ("GET", "/get_quota", None),
    ]
    for method, path, body in unauthenticated:
        call(anonymous, method, path, expected=401, **({"json": body} if body is not None else {}))
        passed(f"Unauthenticated request blocked: {method} {path}")
    bad_origin = new_session()
    call(bad_origin, "POST", "/auth/session", headers={"Origin": "https://invalid.example"}, expected=(401, 403))
    passed("Untrusted browser origin blocked")
    invalid_cookie = new_session()
    invalid_cookie.cookies.set("roboai_xrf_session", "invalid-test-session")
    call(invalid_cookie, "POST", "/auth/session", expected=401)
    call(invalid_cookie, "GET", "/get_quota", expected=401)
    passed("Invalid session cookie blocked")
    for name in ("../escape", "bad/name", "bad\\name", ".hidden", "   "):
        submit(a, ua, "SIMULATION", sim_payload(config, name), expected=400)
    submit(a, ua, "VIS", vis_payload(config, "../escape"), expected=400)
    submit(a, ua, "NOISE", noise_payload(1, "../escape"), expected=400)
    submit(a, ua, "SIMULATION", sim_payload(config, "invalid-beam", beam_on=1), expected=422)
    submit(a, ua, "SIMULATION", {**sim_payload(config, "invalid-thread"), "number_of_threads": 80}, expected=422)
    call(a, "GET", "/get_current_simulation", params={"job_type": "INVALID"}, expected=422)
    call(a, "GET", "/get_simulation_result/not-an-int", expected=422)
    call(a, "GET", "/get_visualization/not-an-int", expected=422)
    call(a, "POST", "/stop_simulation/not-an-int", expected=422)
    call(a, "GET", "/get_simulation_result/0", expected=403)
    call(a, "GET", "/get_visualization/0", expected=403)
    call(a, "POST", "/stop_simulation/0", expected=403)
    passed("Invalid names, numeric bounds, job types, path IDs, and missing records rejected")


def live_tests(config, args):
    section("1. AUTHENTICATION, INITIAL QUOTAS, EMPTY STATE AND VALIDATION")
    a, ua = guest()
    b, ub = guest()
    anonymous = new_session()
    require(ua["id"] != ub["id"] and ua["uuid"] != ub["uuid"], "Guests are not independent")
    passed("Independent users")
    initial = {}
    for session, user in ((a, ua), (b, ub)):
        initial[user["id"]] = quota(session, user)
        require(initial[user["id"]][1]["used_seconds"] == 0, "New guest quota is not zero")
        completed(session, [])
        for kind in ("SIMULATION", "VIS", "NOISE"):
            require(progress(session, user, kind) is None, "New guest has active job")
    passed("Fresh quotas, completed lists and active-job states")
    public_rejections(a, ua, anonymous, config)
    internal_rejections(anonymous, ua)

    section("2. SIMULATION AND VISUALIZATION SUBMISSIONS")
    ja = submit(a, ua, "SIMULATION", sim_payload(config, f"sim-a-{RUN_ID}", args.beam_on))
    observed = job_progress(ja)
    if observed is not None:
        submit(a, ua, "SIMULATION", sim_payload(config, f"duplicate-a-{RUN_ID}", args.beam_on), expected=409)
        call(a, "GET", f"/get_simulation_result/{observed['id']}", expected=409)
        submit(a, ua, "NOISE", noise_payload(int(observed["id"]), f"early-noise-{RUN_ID}"), expected=409)
        completed(a, [])
        passed("Active parent rejects result retrieval and detector noise; active job excluded from history")
    else:
        skipped("A simulation finished before duplicate and incomplete-parent tests")
    # A cannot be visible in B's active job lookup.
    require(progress(b, ub, "SIMULATION") is None, "User B sees user A's active simulation")
    va = submit(a, ua, "VIS", vis_payload(config, f"vis-a-{RUN_ID}"))
    if job_progress(va) is not None:
        submit(a, ua, "VIS", vis_payload(config, f"duplicate-vis-{RUN_ID}"), expected=409)
    else:
        skipped("VIS completed before duplicate check")
    jb = submit(b, ub, "SIMULATION", sim_payload(config, f"sim-b-{RUN_ID}", args.beam_on))
    if job_progress(jb) is not None:
        submit(b, ub, "SIMULATION", sim_payload(config, f"duplicate-b-{RUN_ID}", args.beam_on), expected=409)
    else:
        skipped("B simulation completed before duplicate check")
    vb = submit(b, ub, "VIS", vis_payload(config, f"vis-b-{RUN_ID}"))
    require(len({x["job_id"] for x in (ja, jb, va, vb)}) == 4, "Job IDs must be unique")
    monitor([ja, jb, va, vb], args.monitor_timeout)

    section("3. COMPLETED SIMULATIONS WITH CONFIGURATIONS AND VISUALIZATION DATA")
    completed(a, [ja], [jb, va, vb])
    completed(b, [jb], [ja, va, vb])
    pa, pb = ja["database_id"], jb["database_id"]
    require(pa != pb, "Parent IDs must be unique")
    for vis, own, foreign in ((va, ja, b), (vb, jb, a)):
        visualization(vis)
        call(foreign, "GET", f"/get_visualization/{vis['job_id']}", expected=403)
        call(vis["session"], "GET", f"/get_visualization/{own['job_id']}", expected=400)
    passed("Visualization ownership and job-type restrictions")
    spectra(a, pa, [])
    spectra(b, pb, [])
    call(a, "GET", f"/get_simulation_result/{pb}", expected=403)
    call(b, "GET", f"/get_simulation_result/{pa}", expected=403)
    passed("Cross-user simulation results blocked")

    section("4. DETECTOR NOISE AND SPECTRUM RETRIEVAL")
    submit(a, ua, "NOISE", noise_payload(pb, f"foreign-a-{RUN_ID}"), expected=403)
    submit(b, ub, "NOISE", noise_payload(pa, f"foreign-b-{RUN_ID}"), expected=403)
    na = submit(a, ua, "NOISE", noise_payload(pa, f"noise-a1-{RUN_ID}"))
    if job_progress(na) is not None:
        submit(a, ua, "NOISE", noise_payload(pa, f"duplicate-noise-{RUN_ID}"), expected=409)
        spectra(a, pa, [])
        passed("Active noise excluded from completed spectra")
    else:
        skipped("Noise completed before duplicate and active-result checks")
    nb = submit(b, ub, "NOISE", noise_payload(pb, f"noise-b1-{RUN_ID}"))
    monitor([na, nb], args.monitor_timeout)
    spectra(a, pa, [na])
    spectra(b, pb, [nb])
    call(a, "GET", f"/get_simulation_result/{na['submission']['simulation_id']}", expected=400)
    passed("Noise ID cannot be used as parent simulation ID")
    na2 = submit(a, ua, "NOISE", noise_payload(pa, f"noise-a2-{RUN_ID}", current=0.2))
    monitor([na2], args.monitor_timeout)
    spectra(a, pa, [na, na2])
    spectra(b, pb, [nb])
    call(a, "GET", f"/get_simulation_result/{pb}", expected=403)
    call(b, "GET", f"/get_simulation_result/{pa}", expected=403)
    passed("Completed noise results remain private in both directions")

    section("5. MULTIPLE COMPLETED SIMULATIONS AND CONFIG MAPPING")
    # Change one geometry value to catch incorrect pairing of configs and metadata.
    config2 = copy.deepcopy(config)
    config2["world"]["world_size_x_mm"] = float(config2["world"]["world_size_x_mm"]) * 1.05
    ja2 = submit(a, ua, "SIMULATION", sim_payload(config2, f"sim-a2-{RUN_ID}", args.beam_on))
    monitor([ja2], args.monitor_timeout)
    completed(a, [ja, ja2], [jb, na, na2, va])
    completed(b, [jb], [ja, ja2, nb, vb])
    spectra(a, ja2["database_id"], [])
    spectra(a, pa, [na, na2])
    passed("Multiple parent configs, result isolation by parent, and history filtering")

    section("6. CANCELLATION, OWNERSHIP AND FINAL QUOTAS")
    cancel = submit(a, ua, "SIMULATION", sim_payload(config, f"cancel-a-{RUN_ID}", args.beam_on))
    require(job_progress(cancel) is not None, "Cancellation job finished too fast; increase --beam-on")
    call(b, "POST", f"/stop_simulation/{cancel['job_id']}", expected=403)
    call(anonymous, "POST", f"/stop_simulation/{cancel['job_id']}", expected=401)
    require(job_progress(cancel) is not None, "Cancellation job is already inactive")
    passed("Foreign and unauthenticated cancellations did not stop the job")
    stop(cancel)
    monitor([cancel], args.monitor_timeout)
    call(a, "POST", f"/stop_simulation/{cancel['job_id']}", expected=409)
    passed("Repeated cancellation rejected")
    completed(a, [ja, ja2], [jb, cancel, na, na2, va])
    for session, user in ((a, ua), (b, ub)):
        day, usage = quota(session, user)
        old_day, old_usage = initial[user["id"]]
        if day == old_day:
            require(usage["used_seconds"] > old_usage["used_seconds"], "Monitor did not charge quota")
            passed(f"Quota usage increased: user {user['id']}")
        else:
            skipped(f"Quota increase crossed midnight for user {user['id']}")
        for kind in ("SIMULATION", "VIS", "NOISE"):
            require(progress(session, user, kind) is None, "Test jobs still active")
    section("7. INTERNAL READS AND SDK AUTHENTICATION (WHEN KEYS ARE AVAILABLE)")
    internal_reads(a, ua, ub, ja, jb)
    if all(os.getenv(key) for key in ("MNODE_API_KEY", "JWT_API_KEY")):
        state = call(a, "GET", f"/get_simulation/{cancel['job_id']}/{ua['uuid']}", headers=internal_headers(ua)).json()
        require(str(state["status"]).upper().startswith("CANCELLED"), f"Expected CANCELLED, got {state['status']}")
        passed("Cancellation reached CANCELLED terminal state in database")
    sdk_test(ua)
    print("\nVerify actual Slurm accounting if desired (on Mnode):")
    ids = [str(job["job_id"]) for job in SUBMITTED] + [str(job["merge_id"]) for job in SUBMITTED if job["merge_id"] is not None]
    print("sacct -j " + ",".join(ids) + " --format=JobID,State,Elapsed,ExitCode")
    print("Direct callback write tests: run --callbacks-only --confirm-disposable-db separately.")


def callback_tests():
    """Exercise internal write callbacks on isolated disposable DB, no Slurm jobs."""
    require(all(os.getenv(key) for key in ("MNODE_API_KEY", "JWT_API_KEY")), "Set MNODE_API_KEY and JWT_API_KEY")
    section("ISOLATED DATABASE CALLBACK TESTS")
    a, ua = guest()
    b, ub = guest()
    anonymous = new_session()
    quota(a, ua)
    quota(b, ub)
    internal_rejections(anonymous, ua)
    headers = internal_headers(ua)
    job_id = 1_800_000_000 + int(uuid.uuid4().hex[:6], 16)
    noise_job_id = job_id + 1
    body = registration(ua, job_id)
    # A signed token for A must not register a job for B, or claim B's ID.
    call(a, "POST", "/submit_simulation", headers=headers, json=registration(ub, job_id), expected=(401, 403))
    call(a, "POST", "/submit_simulation", headers=headers, json={**body, "user_id": ub["id"]}, expected=403)
    passed("Internal registration ownership protection")
    data = call(a, "POST", "/submit_simulation", headers=headers, json=body).json()
    parent = int(data["simulation_id"])
    require(data["status"] == "submitted" and parent > 0, "Registration failed")
    active = call(a, "GET", "/get_active_simulations", headers=headers).json()
    require(any(int(item["slurm_job_id"]) == job_id for item in active), "Registered job is not active")
    passed("Internal job registration and active job lookup")
    for state, seconds in (("RUNNING", 7), ("COMPLETED", 12), ("COMPLETED", 12), ("COMPLETED", 8)):
        update = call(a, "POST", "/update_simulation_status", headers=headers,
                      json={str(job_id): status_payload(state, seconds)}).json()
        require(str(job_id) in update["updated_simulations"], "Missing update result")
        item = call(a, "GET", f"/get_simulation/{job_id}/{ua['uuid']}", headers=headers).json()
        require(item["status"] == state and item["total_elapsed_time"] == (7 if state == "RUNNING" else 12), "Wrong state or elapsed time")
        _, usage = quota(a, ua)
        require(usage["used_seconds"] == (7 if state == "RUNNING" else 12), "Quota double charge or incorrect elapsed delta")
    passed("Status updates, elapsed-time deltas, duplicate and stale elapsed updates")
    call(a, "POST", "/update_simulation_reason", headers=headers,
         json={"slurm_job_id": job_id, "status": "COMPLETED", "reason": "integration callback test"})
    item = call(a, "GET", f"/get_simulation/{job_id}/{ua['uuid']}", headers=headers).json()
    require(item["reason"] == "integration callback test", "Reason not stored")
    passed("Update simulation reason")
    call(a, "GET", f"/get_simulation/{job_id}/{ub['uuid']}", headers=internal_headers(ub), expected=404)
    call(a, "GET", f"/get_simulation/{job_id}/{ub['uuid']}", headers=headers, expected=(401, 403))
    passed("Internal lookup ownership and JWT mismatch")
    noise = call(a, "POST", "/submit_simulation", headers=headers,
                 json=registration(ua, noise_job_id, "NOISE", parent)).json()
    noise_id = int(noise["simulation_id"])
    require(noise_id != parent and noise_id > 0, "Invalid noise registration ID")
    inserted = call(a, "POST", "/insert_noise_parameters", headers=headers,
                    json=noise_registration(noise_id, f"callback-noise-{RUN_ID}")).json()
    require(inserted["status"] == "success" and int(inserted["simulation_id"]) == noise_id, "Noise parameter insert failed")
    call(a, "POST", "/update_simulation_status", headers=headers,
         json={str(noise_job_id): status_payload("COMPLETED", 5)})
    item = call(a, "GET", f"/get_simulation/{noise_job_id}/{ua['uuid']}", headers=headers).json()
    require(item["parent_simulation_id"] == parent and item["status"] == "COMPLETED", "Noise parent/status mismatch")
    _, usage = quota(a, ua)
    require(usage["used_seconds"] == 17, "Noise usage not charged correctly")
    _, foreign_usage = quota(b, ub)
    require(foreign_usage["used_seconds"] == 0, "Foreign user charged")
    active = call(a, "GET", "/get_active_simulations", headers=headers).json()
    require(not {job_id, noise_job_id}.intersection(int(x["slurm_job_id"]) for x in active), "Terminal fixture still active")
    passed("Noise parameters inserted, parent linked, quota isolated and active list updated")
    sdk_test(ua)
    print("Synthetic database records remain in this disposable database; no Slurm jobs were submitted.")


def cleanup():
    # Never cancel another user's job or a job not created by this script.
    for job in reversed(SUBMITTED):
        try:
            item = progress(job["session"], job["user"], job["kind"])
            if item is not None and int(item["slurm_job_id"]) == job["job_id"]:
                response = job["session"].post(BASE_URL + f"/stop_simulation/{job['job_id']}", timeout=20)
                print(f"Cleanup cancellation {job['job_id']}: HTTP {response.status_code}")
        except Exception as exc:
            print(f"Cleanup could not verify job {job['job_id']}: {type(exc).__name__}; check Slurm manually")
    if SUBMITTED:
        print("Submitted test job IDs (check on Mnode if necessary):", [j["job_id"] for j in SUBMITTED])


def main():
    global BASE_URL, FRONTEND_URL, POLL_INTERVAL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Existing valid XRF config.json")
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--origin", default=FRONTEND_URL)
    parser.add_argument("--beam-on", type=int, default=BEAM_ON)
    parser.add_argument("--poll-interval", type=float, default=POLL_INTERVAL)
    parser.add_argument("--monitor-timeout", type=float, default=MONITOR_TIMEOUT)
    parser.add_argument("--callbacks-only", action="store_true", help="Synthetic internal tests; no Slurm jobs")
    parser.add_argument("--confirm-disposable-db", action="store_true", help="Confirm API points to disposable DB and Slurm monitor is stopped")
    parser.add_argument("--env-file", help="Optional local env file containing internal test keys; never printed")
    args = parser.parse_args()
    BASE_URL, FRONTEND_URL, POLL_INTERVAL = args.base_url.rstrip("/"), args.origin, args.poll_interval
    require(2 <= args.beam_on <= 3_000_000_000 and args.poll_interval > 0 and args.monitor_timeout > 0, "Invalid test arguments")
    if args.env_file:
        from dotenv import load_dotenv
        require(Path(args.env_file).is_file(), "Env file not found")
        load_dotenv(args.env_file)
    if args.callbacks_only and not args.confirm_disposable_db:
        parser.error("--callbacks-only requires --confirm-disposable-db (disposable backend DB, monitor stopped)")
    print(f"Testing {BASE_URL}; run ID {RUN_ID}")
    try:
        if args.callbacks_only:
            callback_tests()
        else:
            live_tests(load_config(args.config), args)
    except (Exception, KeyboardInterrupt):
        print(f"\nFAILED after {len(PASSED)} passing checks; {len(SKIPPED)} skipped.", flush=True)
        if not args.callbacks_only:
            cleanup()
        raise
    finally:
        for session in SESSIONS:
            session.close()
    print(f"\n{'=' * 60}\nALL EXECUTED CHECKS PASSED: {len(PASSED)} | SKIPPED: {len(SKIPPED)}\n{'=' * 60}")
    for message in SKIPPED:
        print(f"SKIP: {message}")


if __name__ == "__main__":
    main()
