
import logging
import os
from datetime import timedelta
from pathlib import Path

import jwt
import requests
from dotenv import load_dotenv
from fastapi import Cookie, Header, HTTPException, Request
from pydantic import ValidationError
from roboaixrf import RoboAiXrfSimulation

from database.auth import check_browser_origin
from database.database_function import (
    connect_db,
    finland_now,
    get_user_session,
    verify_token,
)
from database.noise_model import NoiseRequest

load_dotenv()

logger = logging.getLogger(__name__)
JWT_API_KEY = os.getenv("JWT_API_KEY")
MNODE_URL = os.getenv("MNODE_URL")
RUN_SIMULATION_API_KEY = os.getenv("RUN_SIMULATION_API_KEY")


def validate_simulation(data: dict, config_path: str | Path):
    try:
        return RoboAiXrfSimulation.from_config(data.copy(), config_path)
    except ValidationError as e:
        raise HTTPException(
            status_code=422,
            detail=e.errors(
                include_context=False,
                include_input=False,
                include_url=False,
            ),
        ) from e


def get_authenticated_user(
    request: Request,
    token: str | None = Header(default=None),
    roboai_xrf_session: str | None = Cookie(default=None),
):
    if not token and not roboai_xrf_session:
        raise HTTPException(401, detail="Authentication required")

    if token and roboai_xrf_session:
        raise HTTPException(400, detail="Use only one authentication method")

    db, cursor = connect_db()

    try:
        if token:
            # Python SDK
            user = verify_token(cursor, token)
        else:
            # React browser session
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                check_browser_origin(request)

            user = get_user_session(cursor, roboai_xrf_session)

        if user is None:
            raise HTTPException(401, detail="Invalid or expired credentials")

        if not user["is_active"]:
            raise HTTPException(403, detail="Account disabled")

        if token and user["role"] == "guest":
            raise HTTPException(403, detail="Guests cannot use API tokens")

        db.commit()
        return user

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def generate_viewer_access_token(user_uuid: str) -> str:
    if not JWT_API_KEY:
        raise HTTPException(503, detail="JWT service is not configured")

    return jwt.encode(
        {
            "user_uuid": user_uuid,
            "exp": finland_now() + timedelta(minutes=5),
        },
        key=JWT_API_KEY,
        algorithm="HS256",
    )


def mnode_headers(user_uuid: str) -> dict[str, str]:
    """All frontend-to-Mnode calls use the same internal key and JWT."""
    if not RUN_SIMULATION_API_KEY or not MNODE_URL:
        raise HTTPException(503, detail="Mnode service is not configured")

    return {
        "x-api-key": RUN_SIMULATION_API_KEY,
        "authorization": f"Bearer {generate_viewer_access_token(user_uuid)}",
    }


def request_simulation(
    config_path,
    config,
    user,
    remaining_minutes,
    is_vis=False,
    beam_on=100,
    number_of_threads=75,
    cluster_nodes=2,
    cluster_chunks_per_node=1,
    random_seed=42,
):
    headers = mnode_headers(user["uuid"])
    headers["is-vis"] = "true" if is_vis else "false"

    # Keep the raw response: database_api handles submission errors.
    return requests.post(
        f"{MNODE_URL}/run_simulation",
        json={
            "simulation_path": str(config_path),
            "uuid": user["uuid"],
            "config": config,
            "beam_on": beam_on,
            "number_of_threads": number_of_threads,
            "cluster_nodes": cluster_nodes,
            "cluster_chunks_per_node": cluster_chunks_per_node,
            "random_seed": random_seed,
            "remaining_minutes": remaining_minutes,
            "user_id": user["id"],
        },
        headers=headers,
        timeout=20,
    )


def request_simulation_progress(user_uuid, job_id):
    # Keep requests exceptions: the progress endpoint handles them.
    response = requests.get(
        f"{MNODE_URL}/get_progress/{job_id}",
        headers=mnode_headers(user_uuid),
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def _request_mnode_json(
    method,
    path,
    user_uuid,
    *,
    timeout=10,
    error_detail,
    forwarded_statuses=(),
    rejection_detail=None,
    **kwargs,
):
    """Shared error handling for operations returning a JSON response."""
    try:
        response = requests.request(
            method,
            f"{MNODE_URL}{path}",
            headers=mnode_headers(user_uuid),
            timeout=timeout,
            **kwargs,
        )
        response.raise_for_status()
        return response.json()

    except requests.exceptions.Timeout as e:
        raise HTTPException(504, detail="Mnode request timed out") from e

    except requests.exceptions.HTTPError as e:
        status = e.response.status_code
        logger.warning("Mnode %s %s returned HTTP %s", method, path, status)

        if status in forwarded_statuses:
            raise HTTPException(status, detail=rejection_detail or error_detail) from e

        raise HTTPException(502, detail=error_detail) from e

    except requests.exceptions.RequestException as e:
        raise HTTPException(502, detail=error_detail) from e


def request_visualization_files(user_uuid, simulation_name):
    return _request_mnode_json(
        "GET",
        f"/get_simulation_files/{user_uuid}/{simulation_name}",
        user_uuid,
        error_detail="Failed to retrieve visualization from MNode",
        forwarded_statuses=(404,),
        rejection_detail="Visualization files not found",
    )


def request_stop_simulation(user_uuid, job_id, merge_id=None):
    return _request_mnode_json(
        "POST",
        f"/stop_simulation/{job_id}",
        user_uuid,
        params={"merge_id": merge_id},
        error_detail="Failed to stop the simulation",
    )
def request_completed_spectra(user_uuid, file_paths):

    return _request_mnode_json(
        "GET",
        "/get_completed_spectra",
        user_uuid,
        params={
            "user_uuid": user_uuid,
            "file_paths": [
                str(path) for path in file_paths
            ]
        },
        timeout=60,
        error_detail="Failed to get completed spectra",
        forwarded_statuses=(403, 404)
    )
    

def request_completed_configs(user_uuid, file_paths):

    return _request_mnode_json(
        "GET",
        "/get_completed_configs",
        user_uuid,
        params={
            "user_uuid": user_uuid,
            "file_paths": [
                str(path) for path in file_paths
            ]
        },
        timeout=60,
        error_detail="Failed to get completed configurations",
        forwarded_statuses=(403, 404)
    )
    
def request_detector_noise(data: NoiseRequest):
    return _request_mnode_json(
        "POST",
        "/apply_detector_noise",
        data.uuid,
        json=data.model_dump(mode="json"),
        timeout=30,
        error_detail="Mnode failed to submit noise job",
        forwarded_statuses=(400, 403, 404, 409, 422),
        rejection_detail="Detector noise request rejected",
    )
