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
import requests
import uuid
import time

BASE_URL = "http://127.0.0.1:8080"
FRONTEND_URL = "http://localhost:3000"

POLL_INTERVAL = 3
MONITOR_TIMEOUT = 1800


# ==========================================
# BUILD CONFIGURATION
# ==========================================

def build_config(config: XRFConfigure) -> dict:

    return {
        "world": {
            "world_material": config.world_material.to_dict(),
            "world_size_x_mm": config.world_size_x_mm,
            "world_size_y_mm": config.world_size_y_mm,
            "world_size_z_mm": config.world_size_z_mm
        },

        "xray_tube": config.xray_tube.to_dict(),
        "sample": config.sample.to_dict(),
        "detector": config.detector.to_dict(),
        "physics": config.physics.model_dump()
    }


# ==========================================
# CREATE GUEST SESSION
# ==========================================

def create_guest():

    session = requests.Session()

    session.headers.update({
        "Origin": FRONTEND_URL,
        "Content-Type": "application/json"
    })

    response = session.post(
        f"{BASE_URL}/auth/session",
        timeout=10
    )

    response.raise_for_status()

    user = response.json()["user"]

    print("\n--- GUEST CREATED ---")
    print("User ID:", user["id"])
    print("UUID:", user["uuid"])

    # Verify cookie reuse

    response = session.post(
        f"{BASE_URL}/auth/session",
        timeout=10
    )

    response.raise_for_status()

    assert response.json()["user"]["uuid"] == user["uuid"]

    print("PASS: Session reuse")

    return session, user


# ==========================================
# SUBMIT NORMAL SIMULATION
# ==========================================

def submit_simulation(
    session,
    user,
    config,
    name,
    beam_on=10000000
):

    simulation_data = {
        "simulation_name": name,
        "config": config,
        "beam_on": beam_on,
        "cluster_node": 2,
        "number_of_threads": 10,
        "cluster_chunks_per_node": 5,
        "random_seed": 42
    }

    response = session.post(
        f"{BASE_URL}/run_simulation",
        json=simulation_data,
        timeout=120
    )

    print(f"\n--- USER {user['id']} SIMULATION ---")
    print("Name:", name)
    print("Status:", response.status_code)
    print("Response:", response.text)

    return response


# ==========================================
# SUBMIT VISUALIZATION
# ==========================================

def submit_visualization(session, user, config, name):

    visualization_data = {
        "simulation_name": name,
        "config": config,
        "random_seed": 42
    }

    response = session.post(
        f"{BASE_URL}/run_visualization",
        json=visualization_data,
        timeout=120
    )

    print(f"\n--- USER {user['id']} VISUALIZATION ---")
    print("Name:", name)
    print("Status:", response.status_code)
    print("Response:", response.text)

    return response


# ==========================================
# GET ACTIVE JOB PROGRESS
# ==========================================

def get_progress(session, user, expected_job_id, job_type, observed_jobs=None):

    response = session.get(
        f"{BASE_URL}/get_current_simulation",
        params={
            "job_type": job_type
        },
        timeout=20
    )

    response.raise_for_status()

    result = response.json()

    if not result["active"]:

        print(
            f"User {user['id']} | "
            f"{job_type} | No active job"
        )

        return False

    simulation = result["simulation"]

    # Verify correct user and job

    assert simulation["job_type"] == job_type

    assert simulation["user_id"] == user["id"]

    assert int(simulation["slurm_job_id"]) == int(
        expected_job_id
    )

    if observed_jobs is not None:
        observed_jobs[int(expected_job_id)] = simulation.copy()

    print(
        f"User {user['id']}",
        "| Type:", job_type,
        "| Job:", simulation["slurm_job_id"],
        "| Status:", simulation["simulation_status"],
        "| Merge:", simulation["merge_status"],
        "| Progress:",
        f"{simulation['completed_percentage'] * 100:.2f}%"
    )

    return True


# ==========================================
# GET VISUALIZATION DATA
# ==========================================

def get_visualization(session, user, job_id):

    print(f"\n--- USER {user['id']} VISUALIZATION DATA ---")
    print("Job ID:", job_id)

    response = session.get(
        f"{BASE_URL}/get_visualization/{job_id}",
        timeout=60
    )

    print("HTTP Status:", response.status_code)

    if not response.ok:
        print("Error:", response.text)
        response.raise_for_status()

    data = response.json()

    assert "geometry" in data
    assert "tracks" in data

    geometry = data["geometry"]
    tracks = data["tracks"]

    assert isinstance(geometry["volumes"], list)
    assert isinstance(geometry["world"], dict)
    assert isinstance(tracks["tracks"], list)

    assert len(geometry["volumes"]) > 0

    print("Received keys:", list(data.keys()))

    print(
        "Number of geometry volumes:",
        len(geometry["volumes"])
    )

    print(
        "Number of photon tracks:",
        len(tracks["tracks"])
    )

    print(
        "Response size:",
        f"{len(response.content) / 1024:.2f} KB"
    )

    print("\nGeometry volumes:")

    for volume in geometry["volumes"]:
        print(" -", volume["name"])

    if "debug" in data:
        print("Debug log length:", len(data["debug"]))

    print("\nPASS: Visualization data retrieved")

    return data


# ==========================================
# TEST UNAUTHORIZED VISUALIZATION ACCESS
# ==========================================

def test_unauthorized_access(session, user, job_id):

    print(f"\n--- VIS OWNERSHIP TEST: USER {user['id']} ---")
    print("Attempting to access job:", job_id)

    response = session.get(
        f"{BASE_URL}/get_visualization/{job_id}",
        timeout=30
    )

    print("Status:", response.status_code)
    print("Response:", response.text[:500])

    assert response.status_code in (403, 404), (
        "SECURITY FAILURE: Unexpected ownership response: "
        f"{response.status_code}"
    )

    print("PASS: Unauthorized visualization access blocked")


# ==========================================
# STOP SIMULATION
# ==========================================

def stop_simulation(session, user, job_id):

    print(f"\n--- USER {user['id']} STOP SIMULATION ---")
    print("Job ID:", job_id)

    response = session.post(
        f"{BASE_URL}/stop_simulation/{job_id}",
        timeout=30
    )

    print("Status:", response.status_code)
    print("Response:", response.text)

    return response


# ==========================================
# TEST UNAUTHORIZED SIMULATION CANCELLATION
# ==========================================

def test_unauthorized_stop(session, user, job_id):

    print("\n--- UNAUTHORIZED CANCELLATION TEST ---")
    print("User:", user["id"])
    print("Attempting to stop job:", job_id)

    response = stop_simulation(
        session,
        user,
        job_id
    )

    assert response.status_code == 403, (
        "SECURITY FAILURE: Unauthorized cancellation "
        f"returned {response.status_code}"
    )

    print("PASS: Unauthorized cancellation blocked")


# ==========================================
# WAIT UNTIL JOB IS NO LONGER ACTIVE
# ==========================================

def wait_until_inactive(
    session,
    user,
    job_id,
    job_type="SIMULATION",
    timeout=120
):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        active = get_progress(
            session,
            user,
            job_id,
            job_type=job_type
        )

        if not active:

            print(
                f"PASS: Job {job_id} "
                "is no longer active"
            )

            return

        time.sleep(POLL_INTERVAL)

    raise TimeoutError(
        f"Job {job_id} is still active after {timeout} seconds"
    )


# ==========================================
# DETECTOR NOISE
# ==========================================

def get_parent_id(submission, observed_jobs, job_id):
    # Prefer the database ID from the submission response if available.
    parent_id = submission.get("simulation_id")
    if parent_id is None:
        parent_id = observed_jobs.get(int(job_id), {}).get("id")

    if parent_id is None:
        raise RuntimeError(
            f"Database ID missing for Slurm job {job_id}. "
            "Return simulation_id from /run_simulation, or capture "
            "the database id from active-job monitoring."
        )

    return int(parent_id)


def submit_noise(session, user, parent_simulation_id, name):
    noise_data = {
        "parent_simulation_id": parent_simulation_id,
        "file_name": name,
        "current_ma": 0.1,
        "live_time_s": 10.0,
        "fwhm_ev": 140.0,
        "fwhm_energy_kev": 5.9,
        "pile_up_window_us": 0.1,
        "detector_gain_kev": 0.025,
        "detector_zero_offset": 0.0,
        "fano_factor": 0.115,
        "pair_creation_energy_ev": 3.6,
        "mca_channels": 2048,
        "chunk_size": 50000,
        "number_of_buckets": 64
    }

    response = session.post(
        f"{BASE_URL}/apply_detector_noise",
        json=noise_data,
        timeout=120
    )

    print(f"\n--- USER {user['id']} DETECTOR NOISE ---")
    print("Parent database ID:", parent_simulation_id)
    print("Name:", name)
    print("Status:", response.status_code)
    print("Response:", response.text)
    return response


def monitor_noise_jobs(jobs):
    pending = list(jobs)
    deadline = time.monotonic() + MONITOR_TIMEOUT

    while pending and time.monotonic() < deadline:
        print("\n--- MONITORING NOISE JOBS ---")
        still_active = []

        for session, user, job_id in pending:
            if get_progress(session, user, job_id, job_type="NOISE"):
                still_active.append((session, user, job_id))
            else:
                print(f"PASS: Noise job {job_id} is no longer active")

        pending = still_active
        if pending:
            time.sleep(POLL_INTERVAL)

    if pending:
        raise TimeoutError("Noise monitoring timeout reached")


# ==========================================
# MAIN TEST
# ==========================================

if __name__ == "__main__":

    config = build_config(build_geometry())

    test_id = uuid.uuid4().hex[:8]

    # ======================================
    # 1. Create two independent guests
    # ======================================

    session_a, user_a = create_guest()
    session_b, user_b = create_guest()

    assert user_a["uuid"] != user_b["uuid"]
    assert user_a["id"] != user_b["id"]

    try:

        # ======================================
        # 2. User A: normal simulation
        # ======================================

        response_a1 = submit_simulation(
            session_a,
            user_a,
            config,
            name=f"user_a_sim_{test_id}"
        )

        response_a1.raise_for_status()

        sim_job_a = response_a1.json()["job_id"]


        # ======================================
        # 3. User A: duplicate simulation
        # ======================================

        response_a2 = submit_simulation(
            session_a,
            user_a,
            config,
            name=f"user_a_duplicate_{test_id}"
        )

        assert response_a2.status_code == 409, (
            "User A duplicate simulation was not blocked"
        )

        print("PASS: User A duplicate simulation blocked")


        # ======================================
        # 4. User A: visualization
        # ======================================

        response_a_vis = submit_visualization(
            session_a,
            user_a,
            config,
            name=f"user_a_vis_{test_id}"
        )

        response_a_vis.raise_for_status()

        vis_job_a = response_a_vis.json()["job_id"]


        # ======================================
        # 5. User B: normal simulation
        # ======================================

        response_b1 = submit_simulation(
            session_b,
            user_b,
            config,
            name=f"user_b_sim_{test_id}"
        )

        response_b1.raise_for_status()

        sim_job_b = response_b1.json()["job_id"]


        # ======================================
        # 6. User B: duplicate simulation
        # ======================================

        response_b2 = submit_simulation(
            session_b,
            user_b,
            config,
            name=f"user_b_duplicate_{test_id}"
        )

        assert response_b2.status_code == 409, (
            "User B duplicate simulation was not blocked"
        )

        print("PASS: User B duplicate simulation blocked")


        # ======================================
        # 7. User B: visualization
        # ======================================

        response_b_vis = submit_visualization(
            session_b,
            user_b,
            config,
            name=f"user_b_vis_{test_id}"
        )

        response_b_vis.raise_for_status()

        vis_job_b = response_b_vis.json()["job_id"]


        # ======================================
        # 8. Display submitted jobs
        # ======================================

        print("\n===== SUBMITTED JOBS =====")

        print("User A simulation:", sim_job_a)
        print("User A visualization:", vis_job_a)

        print("User B simulation:", sim_job_b)
        print("User B visualization:", vis_job_b)


        # ======================================
        # 9. Monitor all four jobs
        # ======================================

        print("\n===== MONITORING ALL JOBS =====")

        deadline = time.monotonic() + MONITOR_TIMEOUT

        active_a_sim = True
        active_a_vis = True

        active_b_sim = True
        active_b_vis = True

        vis_data_a = None
        vis_data_b = None
        observed_jobs = {}

        while time.monotonic() < deadline:

            print("\n------------------------------")

            if active_a_sim:

                active_a_sim = get_progress(
                    session_a,
                    user_a,
                    sim_job_a,
                    job_type="SIMULATION",
                    observed_jobs=observed_jobs
                )

            if active_a_vis:

                active_a_vis = get_progress(
                    session_a,
                    user_a,
                    vis_job_a,
                    job_type="VIS"
                )

                if not active_a_vis:

                    vis_data_a = get_visualization(
                        session_a,
                        user_a,
                        vis_job_a
                    )

            if active_b_sim:

                active_b_sim = get_progress(
                    session_b,
                    user_b,
                    sim_job_b,
                    job_type="SIMULATION",
                    observed_jobs=observed_jobs
                )

            if active_b_vis:

                active_b_vis = get_progress(
                    session_b,
                    user_b,
                    vis_job_b,
                    job_type="VIS"
                )

                if not active_b_vis:

                    vis_data_b = get_visualization(
                        session_b,
                        user_b,
                        vis_job_b
                    )

            if not any([
                active_a_sim,
                active_a_vis,
                active_b_sim,
                active_b_vis
            ]):

                print("\nNo active jobs remaining.")
                break

            time.sleep(POLL_INTERVAL)

        else:

            raise TimeoutError(
                "Monitoring timeout reached"
            )


        # ======================================
        # 10. Verify visualization retrieval
        # ======================================

        assert vis_data_a is not None
        assert vis_data_b is not None


        # ======================================
        # 11. Test visualization ownership
        # ======================================

        test_unauthorized_access(
            session_a,
            user_a,
            vis_job_b
        )

        test_unauthorized_access(
            session_b,
            user_b,
            vis_job_a
        )


        # ======================================
        # DETECTOR NOISE: completed parent jobs
        # ======================================

        print("\n================================")
        print("DETECTOR NOISE TEST")
        print("================================")

        parent_a = get_parent_id(
            response_a1.json(), observed_jobs, sim_job_a
        )
        parent_b = get_parent_id(
            response_b1.json(), observed_jobs, sim_job_b
        )
        assert parent_a != parent_b

        print("User A parent database ID:", parent_a)
        print("User B parent database ID:", parent_b)

        # Neither user may apply noise to the other user's simulation.
        for session, user, parent_id, name in (
            (session_a, user_a, parent_b, f"unauthorized_a_{test_id}"),
            (session_b, user_b, parent_a, f"unauthorized_b_{test_id}")
        ):
            response = submit_noise(session, user, parent_id, name)
            assert response.status_code == 403, (
                f"Expected 403 for foreign parent; got {response.status_code}"
            )
            print("PASS: Foreign parent simulation rejected")

        # Both users apply noise to their own completed simulations.
        response_noise_a = submit_noise(
            session_a, user_a, parent_a, f"noise_a_{test_id}"
        )
        response_noise_a.raise_for_status()
        noise_a = response_noise_a.json()
        assert noise_a["status"] == "submitted"
        assert noise_a["file_name"] == f"noise_a_{test_id}"
        noise_job_a = int(noise_a["job_id"])
        noise_id_a = int(noise_a["simulation_id"])
        assert noise_id_a > 0 and noise_id_a != parent_a

        response_noise_b = submit_noise(
            session_b, user_b, parent_b, f"noise_b_{test_id}"
        )
        response_noise_b.raise_for_status()
        noise_b = response_noise_b.json()
        assert noise_b["status"] == "submitted"
        assert noise_b["file_name"] == f"noise_b_{test_id}"
        noise_job_b = int(noise_b["job_id"])
        noise_id_b = int(noise_b["simulation_id"])
        assert noise_id_b > 0 and noise_id_b != parent_b
        assert noise_id_a != noise_id_b
        assert noise_job_a != noise_job_b

        print("PASS: Both noise submissions accepted")
        print("User A noise job/database ID:", noise_job_a, noise_id_a)
        print("User B noise job/database ID:", noise_job_b, noise_id_b)

        monitor_noise_jobs([
            (session_a, user_a, noise_job_a),
            (session_b, user_b, noise_job_b)
        ])

        print("PASS: Both noise jobs left active monitoring")
        print("Verify final noise status and stored parameters in SQLite.")

        # ======================================
        # 12. Submit a new job for cancellation
        # ======================================

        print("\n================================")
        print("SIMULATION CANCELLATION TEST")
        print("================================")

        response_cancel = submit_simulation(
            session_a,
            user_a,
            config,
            name=f"user_a_cancel_{test_id}",
            beam_on=10000000
        )

        response_cancel.raise_for_status()

        cancellation_job = response_cancel.json()

        cancel_job_id = cancellation_job["job_id"]

        cancel_merge_id = cancellation_job["merge_id"]

        print("\nCancellation test job:", cancel_job_id)
        print("Cancellation merge job:", cancel_merge_id)


        # ======================================
        # 13. Verify job is active
        # ======================================

        active = get_progress(
            session_a,
            user_a,
            cancel_job_id,
            job_type="SIMULATION"
        )

        assert active, (
            "Cancellation test job is not active. "
            "It may have finished too quickly."
        )

        print("PASS: Cancellation test job is active")


        # ======================================
        # 14. User B attempts to stop User A job
        # ======================================

        test_unauthorized_stop(
            session_b,
            user_b,
            cancel_job_id
        )


        # ======================================
        # 15. Verify unauthorized stop did not
        #     remove User A's simulation
        # ======================================

        active = get_progress(
            session_a,
            user_a,
            cancel_job_id,
            job_type="SIMULATION"
        )

        assert active, (
            "Job is no longer active before authorized "
            "cancellation. Check its Slurm status."
        )

        print("PASS: Job remains active")


        # ======================================
        # 16. User A stops own simulation
        # ======================================

        response_stop = stop_simulation(
            session_a,
            user_a,
            cancel_job_id
        )

        response_stop.raise_for_status()

        stop_data = response_stop.json()

        assert int(stop_data["job_id"]) == int(
            cancel_job_id
        )

        assert stop_data["status"] in (
            "cancellation_requested",
            "Stopped"
        )

        if cancel_merge_id is not None:

            assert int(stop_data["merge_id"]) == int(
                cancel_merge_id
            )

        print("PASS: Authorized cancellation requested")


        # ======================================
        # 17. Wait for monitoring agent
        # ======================================

        print("\n--- MONITORING CANCELLED JOB ---")

        wait_until_inactive(
            session_a,
            user_a,
            cancel_job_id,
            job_type="SIMULATION",
            timeout=120
        )


        # ======================================
        # 18. Attempt to stop the same job again
        # ======================================

        print("\n--- REPEATED CANCELLATION TEST ---")

        response_repeat = stop_simulation(
            session_a,
            user_a,
            cancel_job_id
        )

        assert response_repeat.status_code == 409, (
            "Expected HTTP 409 for inactive simulation, "
            f"received {response_repeat.status_code}"
        )

        print("PASS: Repeated cancellation blocked")


        # ======================================
        # 19. Test cancellation without login
        # ======================================

        print("\n--- UNAUTHENTICATED CANCELLATION TEST ---")

        response_no_auth = requests.post(
            f"{BASE_URL}/stop_simulation/{cancel_job_id}",
            headers={
                "Origin": FRONTEND_URL
            },
            timeout=20
        )

        print("Status:", response_no_auth.status_code)

        assert response_no_auth.status_code == 401

        print("PASS: Unauthenticated cancellation blocked")


        # ======================================
        # 20. Final test results
        # ======================================

        print("\n================================")
        print("ALL API INTEGRATION TESTS PASSED")
        print("================================")

        print("PASS: Guest authentication")
        print("PASS: Cookie reuse")
        print("PASS: Independent user sessions")
        print("PASS: Multiple-user submission")
        print("PASS: Duplicate simulation protection")
        print("PASS: Simulation monitoring")
        print("PASS: Visualization submission")
        print("PASS: Visualization monitoring")
        print("PASS: Geometry retrieval")
        print("PASS: Photon track retrieval")
        print("PASS: Visualization ownership protection")
        print("PASS: Unauthorized cancellation blocked")
        print("PASS: Authorized cancellation requested")
        print("PASS: Job removed from active monitoring")
        print("PASS: Repeated cancellation blocked")
        print("PASS: Unauthenticated cancellation blocked")
        print("PASS: Noise parent ownership protection")
        print("PASS: Detector noise submission for both users")
        print("PASS: Noise jobs left active monitoring")

        print("\n--- FINAL JOB INFORMATION ---")

        print("User A simulation:", sim_job_a)
        print("User A visualization:", vis_job_a)

        print("User B simulation:", sim_job_b)
        print("User B visualization:", vis_job_b)

        print("Cancellation test job:", cancel_job_id)
        print("Cancellation merge job:", cancel_merge_id)
        print("User A noise job:", noise_job_a)
        print("User B noise job:", noise_job_b)
        print("Noise database IDs:", noise_id_a, noise_id_b)

        print("\nVerify final Slurm states on Mnode:")
        print(
            f"sacct -j {noise_job_a},{noise_job_b} "
            "--format=JobID,State,Elapsed,ExitCode"
        )

        print(
            f"sacct -j {cancel_job_id},{cancel_merge_id} "
            "--format=JobID,State,Elapsed,ExitCode"
        )

    finally:

        session_a.close()
        session_b.close()