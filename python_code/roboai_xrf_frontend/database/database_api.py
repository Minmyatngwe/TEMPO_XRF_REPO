
import json
import logging
import os
from pathlib import Path
from typing import Literal

import requests
from dotenv import load_dotenv
from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from database.auth import check_authorization, check_browser_origin, create_cookies, verify_api_key
from database.client import (
    get_authenticated_user,
    request_detector_noise,
    request_simulation,
    request_simulation_progress,
    request_stop_simulation,
    request_visualization_files,
    validate_simulation,
    request_completed_spectra,
    request_completed_configs,
)
from database.database_function import (
    check_simulation_ownership,
    connect_db,
    create_guest_new_session,
    finland_now,
    generate_api_token,
    get_completed_user_simulation,
    get_noise_config,
    get_or_create_daily_quota,
    get_parent_simulation,
    get_simulation_config_path,
    get_spectrum_value,
    get_user_by_uuid,
    get_user_session,
    insert_noise_parameters,
    is_job_running,
    is_simulation_running,
    set_simulation_reason,
    simulation_submitted,
    update_simulation_status,
    update_status_reason,
    update_usage_quota,
    get_noise_files_by_parent_id
)
from database.limit import check_user_simulation_limits
from database.noise_model import NoiseRequest, NoiseSubmission, RemoteNoiseRequest

load_dotenv()
logger = logging.getLogger(__name__)
MNODE_API_KEY = os.getenv("MNODE_API_KEY")
FRONT_FASTAPI_API_KEY = os.getenv("FRONT_FASTAPI_API_KEY")
app = FastAPI()


# Request models


class RemoteSimulationRequest(BaseModel):
    simulation_name: str = Field(min_length=1, max_length=100)
    config: dict
    beam_on: int = Field(ge=2, le=3000000000)
    cluster_node: int = Field(ge=1, default=2, le=20)
    number_of_threads: int = Field(default=75, ge=1, le=79)
    cluster_chunks_per_node: int = Field(ge=1, le=50)
    random_seed: int


class VisualizationRequest(BaseModel):
    simulation_name: str = Field(
        min_length=1,
        max_length=100
    )
    config: dict
    random_seed: int = 42


class APITokenRequest(BaseModel):
    user_uuid: str
    api_key_name: str = Field(min_length=2, max_length=20)
    expires_day: Literal[30, 60, 90, 120] = 90


class SimulationRequest(BaseModel):
    user_id: int
    user_uuid: str
    slurm_job_id: int

    merge_job_id: int | None = None
    merge_status: str | None = None

    job_type: Literal["SIMULATION", "NOISE", "VIS"] = "SIMULATION"
    simulation_status: str

    submitted_at: int

    beam_on: int
    cpus: int
    n_nodes: int
    node_names: str

    random_seed: int

    file_path: str
    shards_count: int
    partition: str

    parent_simulation_id: int | None = None


class SimulationStatus(BaseModel):
    status: str
    simulation_status: str
    merge_status: str | None

    node_names: list[str]
    n_nodes: int

    total_elapsed_time: int
    simulation_elapsed_time: int
    merging_elapsed_time: int

    simulation_started_at: int | None = None
    simulation_finished_at: int | None = None

    merging_started_at: int | None = None
    merging_finished_at: int | None = None


class SimulationReason(BaseModel):
    slurm_job_id: int
    status: str
    reason: str | None = None


# Shared validation and quota helpers


def validate_name(name: str) -> None:
    if (
        not name
        or not name.strip()
        or len(name) > 200
        or name.startswith(".")
        or "/" in name
        or "\\" in name
        or "\x00" in name
    ):
        raise HTTPException(400, detail="Invalid file or folder name")


def verify_user_id(cursor, user_id: int, user_uuid: str):
    cursor.execute(
        "SELECT 1 FROM users WHERE id = ? AND uuid = ?",
        (user_id, user_uuid)
    )
    if cursor.fetchone() is None:
        raise HTTPException(status_code=403, detail="Invalid user ownership")


def get_remaining_minutes(db, cursor, user: dict) -> int:
    """Initialize today's quota and return the remaining whole minutes."""
    quota = get_or_create_daily_quota(
        cursor, user, finland_now().date().isoformat()
    )

    if quota is None:
        raise HTTPException(500, detail="Failed to retrieve computation quota")

    db.commit()
    remaining_seconds = max(0, quota["limit_seconds"] - quota["used_seconds"])
    remaining_minutes = remaining_seconds // 60

    if remaining_minutes < 1:
        raise HTTPException(403, detail="Insufficient computation quota.")

    return remaining_minutes


# Public API (browser sessions or SDK tokens)


@app.post("/auth/session")
def user_session(
    request: Request,
    response: Response,
    roboai_xrf_session: str | None = Cookie(default=None)
):

    check_browser_origin(request=request)

    db, cursor = connect_db()

    try:

        if roboai_xrf_session is None:

            session_token = create_guest_new_session(cursor)

            user = get_user_session(cursor, session_token)

            if user is None:
                raise HTTPException(
                    status_code=500,
                    detail="Failed to create a guest session"
                )

            db.commit()

            create_cookies(response, session_token)

        else:

            session_token = roboai_xrf_session

            user = get_user_session(cursor, session_token)

            if user is None:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid or expired session"
                )

        return {"user": user}

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


@app.post("/run_simulation")
def run_simulation(
    data: RemoteSimulationRequest,
    user: dict = Depends(get_authenticated_user),
):
    validate_name(data.simulation_name)
    check_user_simulation_limits(user, data)

    db, cursor = connect_db()
    try:
        if is_simulation_running(cursor, user["uuid"]) is not None:
            raise HTTPException(409, detail="Simulation already running")

        remaining_minutes = get_remaining_minutes(db, cursor, user)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    try:
        config_path = Path("storage") / user["uuid"] / data.simulation_name
        validate_simulation(data.config, config_path)
        response = request_simulation(
            config_path=config_path,
            user=user,
            is_vis=False,
            config=data.config,
            beam_on=data.beam_on,
            number_of_threads=data.number_of_threads,
            cluster_nodes=data.cluster_node,
            cluster_chunks_per_node=data.cluster_chunks_per_node,
            random_seed=data.random_seed,
            remaining_minutes=remaining_minutes,
        )
        response.raise_for_status()
        result = response.json()
        return {
            "status": "submitted",
            "job_id": result["job_id"],
            "merge_id": result["merge_id"],
        }
    except HTTPException:
        raise
    except requests.exceptions.HTTPError as e:
        logger.exception("Mnode returned an HTTP error")
        raise HTTPException(e.response.status_code, detail="Mnode failed to run simulation") from e
    except requests.exceptions.Timeout as e:
        raise HTTPException(504, detail="Mnode request timed out") from e
    except requests.exceptions.ConnectionError as e:
        raise HTTPException(502, detail="Cannot connect to computation server") from e
    except Exception as e:
        logger.exception("Unexpected simulation error")
        raise HTTPException(500, detail="Internal server error") from e


@app.post("/run_visualization")
def run_visualization(
    data: VisualizationRequest,
    user: dict = Depends(get_authenticated_user),
):
    validate_name(data.simulation_name)

    db, cursor = connect_db()
    try:
        if is_simulation_running(cursor, user["uuid"], job_type="VIS") is not None:
            raise HTTPException(409, detail="Visualization already running")

        # The monitor charges VIS jobs too. Ensure today's quota row exists.
        quota = get_or_create_daily_quota(cursor, user, finland_now().date().isoformat())
        if quota is None:
            raise HTTPException(500, detail="Failed to retrieve computation quota")
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    try:
        config_path = Path("storage") / user["uuid"] / data.simulation_name
        validate_simulation(data.config, config_path)
        response = request_simulation(
            config_path=config_path,
            user=user,
            config=data.config,
            is_vis=True,
            beam_on=100,
            number_of_threads=10,
            cluster_nodes=1,
            cluster_chunks_per_node=1,
            random_seed=data.random_seed,
            remaining_minutes=2,
        )
        response.raise_for_status()
        result = response.json()
        return {
            "status": "submitted",
            "job_id": result["job_id"],
            "merge_id": result["merge_id"],
        }
    except HTTPException:
        raise
    except requests.exceptions.Timeout as e:
        raise HTTPException(504, detail="Mnode request timed out") from e
    except requests.exceptions.RequestException as e:
        logger.exception("Visualization request failed")
        raise HTTPException(502, detail="Failed to submit visualization") from e
    except Exception as e:
        logger.exception("Unexpected visualization error")
        raise HTTPException(500, detail="Internal server error") from e


@app.get("/get_current_simulation")
def get_current_simulation(
    job_type: Literal["SIMULATION", "NOISE", "VIS"] = "SIMULATION",
    user: dict = Depends(get_authenticated_user)
):

    db, cursor = connect_db()

    try:

        simulation = is_simulation_running(
            cursor,
            user["uuid"],
            job_type=job_type
        )

    finally:
        db.close()

    if simulation is None:
        return {
            "active": False,
            "simulation": None
        }

    try:

        progress = request_simulation_progress(
            user_uuid=user["uuid"],
            job_id=simulation["slurm_job_id"]
        )

        simulation["completed_percentage"] = (
            progress["completed_percentage"]
        )

        return {
            "active": True,
            "simulation": simulation
        }

    except requests.exceptions.Timeout as e:

        raise HTTPException(
            status_code=504,
            detail="Mnode request timed out"
        ) from e

    except requests.exceptions.RequestException as e:

        logger.exception("Failed to retrieve simulation progress")

        raise HTTPException(
            status_code=502,
            detail="Failed to retrieve simulation progress"
        ) from e


@app.get("/get_visualization/{job_id}")
def get_visualization(
    job_id: int,
    user: dict = Depends(get_authenticated_user),
):
    user_uuid = user["uuid"]
    db, cursor = connect_db()
    try:
        simulation = check_simulation_ownership(cursor, job_id=job_id, user_uuid=user_uuid)
        if simulation is None:
            raise HTTPException(403, detail="Invalid simulation request")
        if simulation["job_type"] != "VIS":
            raise HTTPException(400, detail="Job is not a visualization")
        if simulation["simulation_status"] != "COMPLETED":
            raise HTTPException(409, detail="Visualization has not completed successfully")

        simulation_name = Path(simulation["file_path"]).name
    finally:
        db.close()

    return request_visualization_files(user_uuid, simulation_name)


@app.post("/stop_simulation/{job_id}")
def stop_simulation(
    job_id: int,
    user: dict = Depends(get_authenticated_user),
):
    user_uuid = user["uuid"]
    db, cursor = connect_db()
    try:
        simulation = check_simulation_ownership(cursor, job_id=job_id, user_uuid=user_uuid)
        if simulation is None:
            raise HTTPException(403, detail="Invalid simulation request")

        running_simulation = is_job_running(cursor, job_id)
        if running_simulation is None:
            raise HTTPException(409, detail="Simulation is no longer active")

        merge_id = running_simulation["merge_job_id"]
    finally:
        db.close()

    response = request_stop_simulation(user_uuid, job_id, merge_id)

    # Record the request, not the terminal state. Slurm's monitor confirms it.
    db, cursor = connect_db()
    try:
        set_simulation_reason(cursor, job_id, "Cancellation requested by user")
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Cancellation requested, but reason could not be saved")
    finally:
        db.close()

    return response


@app.post("/apply_detector_noise")
def apply_detector_noise(
    data: RemoteNoiseRequest,
    user: dict = Depends(get_authenticated_user)
):

    user_uuid = user["uuid"]

    validate_name(data.file_name)

    db, cursor = connect_db()

    try:

        simulation = get_parent_simulation(
            cursor,
            data.parent_simulation_id,
            user_uuid
        )

        if simulation is None:
            raise HTTPException(
                status_code=403,
                detail="Invalid parent simulation"
            )

        if simulation["status"] != "COMPLETED":
            raise HTTPException(
                status_code=409,
                detail="Parent simulation has not completed"
            )

        running_noise = is_simulation_running(
            cursor,
            user_uuid,
            job_type="NOISE"
        )

        if running_noise is not None:
            raise HTTPException(
                status_code=409,
                detail="Detector noise job already running"
            )

        remaining_minutes = get_remaining_minutes(db, cursor, user)

        simulation_name = Path(
            simulation["file_path"]
        ).name

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    noise_request = NoiseRequest(
        **data.model_dump(),
        uuid=user_uuid,
        user_id=user["id"],
        folder_name=simulation_name,
        remaining_minutes=remaining_minutes
    )

    return request_detector_noise(noise_request)


# Internal Mnode callbacks — keep these routes


@app.post("/submit_simulation")
def submit_simulation(
    data: SimulationRequest,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None)
):

    verify_api_key(x_api_key, MNODE_API_KEY)

    user_uuid = check_authorization(
        authorization,
        data.user_uuid
    )

    db, cursor = connect_db()

    try:

        verify_user_id(
            cursor,
            data.user_id,
            user_uuid
        )

        simulation_id = simulation_submitted(
            cursor,
            user_id=data.user_id,
            slurm_job_id=data.slurm_job_id,
            merge_job_id=data.merge_job_id,
            merge_status=data.merge_status,
            simulation_status=data.simulation_status,
            submitted_at=data.submitted_at,
            beam_on=data.beam_on,
            cpus=data.cpus,
            n_nodes=data.n_nodes,
            node_names=data.node_names,
            random_seed=data.random_seed,
            file_path=data.file_path,
            shards_count=data.shards_count,
            partition=data.partition,
            job_type=data.job_type,
            parent_simulation_id=data.parent_simulation_id
        )

        db.commit()

        return {
            "status": "submitted",
            "simulation_id": simulation_id
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as e:
        db.rollback()

        logger.exception("Failed to register simulation")

        raise HTTPException(
            status_code=500,
            detail="Failed to submit simulation."
        ) from e

    finally:
        db.close()


@app.get("/get_simulation/{slurm_job_id}/{user_uuid}")
def get_simulation(
    slurm_job_id: int,
    user_uuid: str,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
):
    verify_api_key(x_api_key, MNODE_API_KEY)
    user_uuid = check_authorization(authorization, user_uuid)

    db, cursor = connect_db()
    try:
        simulation = check_simulation_ownership(cursor, job_id=slurm_job_id, user_uuid=user_uuid)
        if simulation is None:
            raise HTTPException(404, detail="Simulation not found")

        # Preserve the old response field used by internal clients.
        return {**simulation, "user_uuid": user_uuid}
    finally:
        db.close()


@app.get("/get_active_simulations")
def get_active_simulation(x_api_key: str = Header(default=None)):
    verify_api_key(x_api_key, MNODE_API_KEY)

    db, cursor = connect_db()

    try:
        cursor.execute("""
            SELECT slurm_job_id, merge_job_id
            FROM simulations
            WHERE UPPER(status) IN ('RUNNING', 'PENDING')
                OR UPPER(merge_status) IN ('RUNNING', 'PENDING')
                OR UPPER(simulation_status) IN ('RUNNING', 'PENDING')
            ORDER BY submitted_at ASC
        """)

        simulations = cursor.fetchall()

        columns = [
            column[0] for column in cursor.description
        ]

        return [
            dict(zip(columns, simulation))
            for simulation in simulations
        ]

    finally:
        db.close()


@app.post("/update_simulation_status")
def update_simulation_status_endpoint(
    data: dict[str, SimulationStatus],
    x_api_key: str = Header(default=None)
):
    if not MNODE_API_KEY or x_api_key != MNODE_API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    db, cursor = connect_db()

    updated_simulations = {}

    try:
        db.execute("BEGIN IMMEDIATE")

        for job_id, status_data in data.items():

            cursor.execute("""
                SELECT total_elapsed_time
                FROM simulations
                WHERE slurm_job_id = ?
            """, (int(job_id),))

            previous = cursor.fetchone()

            if previous is None:
                continue

            previous_elapsed = int(previous[0] or 0)

            current_elapsed = max(
                previous_elapsed,
                status_data.total_elapsed_time
            )

            elapsed_difference = (
                current_elapsed - previous_elapsed
            )

            simulation = update_simulation_status(
                db,
                cursor,
                job_id=int(job_id),
                status=status_data.status,
                simulation_status=status_data.simulation_status,
                merge_status=status_data.merge_status,
                n_nodes=status_data.n_nodes,
                simulation_elapsed_time=status_data.simulation_elapsed_time,
                merging_elapsed_time=status_data.merging_elapsed_time,
                total_elapsed_time=current_elapsed,
                simulation_started_at=status_data.simulation_started_at,
                simulation_finished_at=status_data.simulation_finished_at,
                merging_started_at=status_data.merging_started_at,
                merging_finished_at=status_data.merging_finished_at,
                node_names=",".join(status_data.node_names)
            )

            if simulation is None:
                continue

            updated_quota = update_usage_quota(
                db,
                cursor,
                user_id=simulation["user_id"],
                today=finland_now().date().isoformat(),
                used_seconds=elapsed_difference
            )

            if updated_quota is None:
                raise RuntimeError(
                    f"Failed to update quota for job {job_id}"
                )

            updated_simulations[job_id] = updated_quota

        db.commit()

        logger.info("Updated %d simulations", len(updated_simulations))

        return {
            "updated_simulations": updated_simulations
        }

    except Exception as e:
        db.rollback()
        logger.exception("Database operation failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to update simulation status."
        )

    finally:
        db.close()


@app.post("/insert_noise_parameters")
def submit_noise_parameter(
    data: NoiseSubmission,
    x_api_key: str = Header(default=None)
):

    if not MNODE_API_KEY or x_api_key != MNODE_API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    db, cursor = connect_db()

    try:

        insert_noise_parameters(
            db,
            cursor,
            data
        )

        db.commit()

        return {
            "status": "success",
            "simulation_id": data.simulation_id
        }

    except Exception as e:

        db.rollback()

        logger.exception("Noise parameter insertion failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to insert noise parameters"
        ) from e

    finally:
        db.close()


@app.post("/update_simulation_reason")
def update_simulation_reason(
    data: SimulationReason,
    x_api_key: str = Header(default=None)
):
    if not MNODE_API_KEY or x_api_key != MNODE_API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    db, cursor = connect_db()

    try:
        update_status_reason(
            cursor,
            slurm_job_id=data.slurm_job_id,
            status=data.status,
            reason=data.reason
        )
        db.commit()
        return {"message": "Simulation reason updated successfully."}

    except Exception as e:
        db.rollback()
        logger.exception("Database operation failed")
        raise HTTPException(
            status_code=500,
            detail="Failed to update simulation reason."
        )

    finally:
        db.close()


# Legacy API — retained for compatibility; migrate separately


@app.post("/api_token")
def get_api_token(
    data: APITokenRequest,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None),
):
    verify_api_key(x_api_key, FRONT_FASTAPI_API_KEY)
    user_uuid = check_authorization(authorization, data.user_uuid)

    db, cursor = connect_db()
    try:
        user = get_user_by_uuid(cursor, user_uuid)
        verify_user_id(cursor, user["id"], user_uuid)
        api_token = generate_api_token(db, cursor, user["id"], data.api_key_name, data.expires_day)
        return {"api_token": api_token}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.exception("Failed to create API token")
        raise HTTPException(500, detail="Failed to create API token") from e
    finally:
        db.close()
        

@app.get("/get_completed_simulations")
def get_completed_simulations(
    user: dict = Depends(get_authenticated_user)
):
    db, cursor = connect_db()

    try:

        simulations = get_completed_user_simulation(
            db,
            cursor,
            user_id=user["id"],
            job_type="SIMULATION",
            include_file_path=True
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception("Database operation failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to get simulation files"
        )

    finally:
        db.close()

    if not simulations:
        return {"completed_files": []}

    file_paths = [
        simulation.pop("file_path")
        for simulation in simulations
    ]

    response = request_completed_configs(
        user_uuid=user["uuid"],
        file_paths=file_paths
    )

    configs = response["configs"]

    if len(configs) != len(simulations):
        raise HTTPException(
            502,
            detail="Configuration response mismatch"
        )

    for simulation, config in zip(simulations, configs):

        simulation["config"] = config

    return {"completed_files": simulations}

        
@app.get("/get_simulation_result/{parent_simulation_id}")
def get_simulation_result(
    parent_simulation_id: int,
    user: dict = Depends(get_authenticated_user)
):
    user_uuid = user["uuid"]

    db, cursor = connect_db()

    try:
        simulation = check_simulation_ownership(
            cursor,
            user_uuid=user_uuid,
            simulation_id=parent_simulation_id
        )

        if simulation is None:
            raise HTTPException(
                403,
                detail="Invalid simulation request"
            )

        if simulation["job_type"] != "SIMULATION":
            raise HTTPException(
                400,
                detail="Id is not simulation job type"
            )

        if simulation["status"] != "COMPLETED":
            raise HTTPException(
                409,
                detail="Simulation has not completed successfully"
            )

        spectrum_file_paths = get_noise_files_by_parent_id(
            cursor,
            parent_simulation_id
        )

    finally:
        db.close()

    if not spectrum_file_paths:
        return {"spectra": []}

    return request_completed_spectra(
        user_uuid=user_uuid,
        file_paths=spectrum_file_paths
    )
        

@app.get("/get_quota")
def get_quota_usage(
    user: dict = Depends(get_authenticated_user)
):
    db, cursor = connect_db()

    try:
        usage = get_or_create_daily_quota(
            cursor,
            user,
            finland_now().date().isoformat()
        )

        if usage is None:
            raise HTTPException(
                status_code=500,
                detail="Failed to retrieve quota"
            )

        db.commit()

        return {
            "user_id": user["id"],
            "role": user["role"],
            "limit_seconds": usage["limit_seconds"],
            "used_seconds": usage["used_seconds"],
            "remaining_seconds": max(
                0,
                usage["limit_seconds"] - usage["used_seconds"]
            )
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        

        
        
@app.get("/get_simulation_config")
def get_simulation_config(
    user_id: int,
    user_uuid: str,
    simulation_id: int,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None),
):

    verify_api_key(x_api_key, FRONT_FASTAPI_API_KEY)
    user_uuid = check_authorization(authorization, user_uuid)

    db, cursor = connect_db()

    try:
        verify_user_id(cursor, user_id, user_uuid)

        file_path = get_simulation_config_path(
            db, cursor, user_id, simulation_id
        )

        with open(file_path, "r") as f:
            config = json.load(f)

        return {"config": config}

    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(
            status_code=404,
            detail=str(e)
        )

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        db.close()


@app.get("/get_noise_config")
def get_noise_config_endpoint(
    user_id: int,
    user_uuid: str,
    simulation_id: int,
    x_api_key: str = Header(default=None),

    authorization: str | None = Header(default=None)

):
    verify_api_key(x_api_key, FRONT_FASTAPI_API_KEY)
    user_uuid = check_authorization(authorization, user_uuid)

    db, cursor = connect_db()

    try:
        verify_user_id(cursor, user_id, user_uuid)

        config = get_noise_config(
            db, cursor, user_id, simulation_id
        )

        if config is None:
            raise HTTPException(
                status_code=404,
                detail="Noise configuration not found"
            )

        return {"config": config}

    finally:
        db.close()


@app.get("/get_noise_spectrum")
def get_noise_spectrum(
    user_id: int,
    user_uuid: str,
    noise_simulation_id: int,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None)

):
    verify_api_key(x_api_key, FRONT_FASTAPI_API_KEY)

    user_uuid = check_authorization(authorization, user_uuid)

    db, cursor = connect_db()

    try:
        verify_user_id(cursor, user_id, user_uuid)

        data = get_spectrum_value(
            db, cursor, user_id, noise_simulation_id
        )

        return {"spectrum": data}

    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    except HTTPException:
        raise

    except Exception as e:
        logger.exception("Database operation failed")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve spectrum"
        )

    finally:
        db.close()


@app.get("/get_parent_simulation/{user_uuid}/{simulation_id}")
def get_parent_simulation_api(
    user_uuid: str,
    simulation_id: int,
    x_api_key: str = Header(default=None),
):
    # Legacy Mnode callback; retained until all callers are checked.
    if not MNODE_API_KEY or x_api_key != MNODE_API_KEY:
        raise HTTPException(401, detail="Unauthorized")

    db, cursor = connect_db()
    try:
        simulation = get_parent_simulation(cursor, simulation_id, user_uuid)
        if simulation is None:
            raise HTTPException(404, detail="Parent simulation not found")
        return simulation
    finally:
        db.close()
