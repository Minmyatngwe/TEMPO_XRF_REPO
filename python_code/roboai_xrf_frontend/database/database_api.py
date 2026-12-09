from fastapi import FastAPI, HTTPException,Header
import os
from database.database_function import (
    connect_db,
    check_daily_quota,
    finland_now,simulation_submitted,update_simulation_status,update_usage_quota,update_status_reason,get_completed_user_simulation,get_simulation_config_path,insert_noise_parameters,
    get_noise_config,get_spectrum_value,get_parent_simulation,
)
import sqlite3
from dotenv import load_dotenv
from pydantic import BaseModel,Field
from typing import Annotated
from typing import Literal
import json
import secrets
import jwt
    

env=load_dotenv()
MNODE_API_KEY=os.getenv("MNODE_API_KEY")
FRONT_FASTAPI_API_KEY=os.getenv("FRONT_FASTAPI_API_KEY")
JWT_API_KEY=os.getenv("JWT_API_KEY")
app = FastAPI()


async def verify_api_key(received_key, expected_key):

    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="API service is not configured"
        )

    if not received_key:
        raise HTTPException(
            status_code=401,
            detail="API key is missing"
        )

    if not secrets.compare_digest(
        received_key, expected_key
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid API key"
        )


async def check_authorization(
    authorization: str | None,
    requested_uuid: str | None = None
):

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid authorization"
        )

    token = authorization.split(" ", 1)[1]

    try:
        payload = jwt.decode(
            token,
            key=JWT_API_KEY,
            algorithms=["HS256"],
            options={"require": ["user_uuid","exp"]}
        )

        authenticated_uuid = payload["user_uuid"]

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    # Ownership verification
    if requested_uuid is not None:
        if authenticated_uuid != requested_uuid:
            raise HTTPException(
                status_code=403,
                detail="You do not own this simulation"
            )

    return authenticated_uuid


def verify_user_id(cursor, user_id: int, user_uuid: str):
    cursor.execute(
        "SELECT 1 FROM users WHERE id = ? AND uuid = ?",
        (user_id, user_uuid)
    )
    if cursor.fetchone() is None:
        raise HTTPException(status_code=403, detail="Invalid user ownership")


@app.get("/quota/{user_uuid}")
async def get_quota(user_uuid: str,x_api_key:str=Header(default=None),authorization: str | None = Header(default=None)):
    
    await verify_api_key(x_api_key,MNODE_API_KEY)
    user_uuid= await check_authorization(authorization,user_uuid)
    db, cursor = connect_db()
    
    cursor.execute(
        """
        SELECT users.id,users.role,daily_quotas.limit_seconds,daily_quotas.used_seconds
        FROM users,daily_quotas
        WHERE users.id=daily_quotas.user_id AND users.uuid=? AND daily_quotas.date=?
        """,(user_uuid,finland_now().date().isoformat())
        
    )
    user=cursor.fetchone()
    
    if not user:
        db.close()
        raise HTTPException(status_code=404, detail="User not found")
    else:
        columns = [column[0] for column in cursor.description]
        user = dict(zip(columns, user))
        db.close()
        return user
        
class SimulationRequest(BaseModel):
    user_id: int
    user_uuid:str
    slurm_job_id: int

    merge_job_id: int | None = None
    merge_status: str | None = None

    job_type: Literal["SIMULATION", "NOISE", "VIS"] = "SIMULATION"
    simulation_status: str

    submitted_at: str
    random_seed: int = 42

    beam_on: int
    cpus: int
    n_nodes: int
    node_names: str

    file_path: str
    shards_count: int
    partition: str

    parent_simulation_id: int | None = None

@app.post("/submit_simulation")
async def submit_simulation(
    data: SimulationRequest,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None)
):
    await verify_api_key(x_api_key,MNODE_API_KEY)
    user_uuid= await check_authorization(authorization,data.user_uuid)


    db, cursor = connect_db()

    try:

        verify_user_id(cursor, data.user_id, user_uuid)

        check_quota = check_daily_quota(
            db,
            cursor,
            data.user_id,
            finland_now().date().isoformat()
        )

        if check_quota is None:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )

        simulation_id=simulation_submitted(
            db,
            cursor,
            user_id=data.user_id,
            slurm_job_id=data.slurm_job_id,
            merge_job_id=data.merge_job_id,
            merge_status=data.merge_status,
            simulation_status=data.simulation_status,
            submitted_at=data.submitted_at,
            random_seed=data.random_seed,
            beam_on=data.beam_on,
            cpus=data.cpus,
            n_nodes=data.n_nodes,
            node_names=data.node_names,
            file_path=data.file_path,
            shards_count=data.shards_count,
            partition=data.partition,
            job_type=data.job_type,
            parent_simulation_id=data.parent_simulation_id
        )

        return {
            "status": "submitted",
            "simulation_id": simulation_id
        }
    except HTTPException:
        raise

    except Exception as e:
        db.rollback()
        print(e)

        raise HTTPException(
            status_code=500,
            detail="Failed to submit simulation."
        )

    finally:
        db.close()

@app.get("/get_simulation/{slurm_job_id}/{user_uuid}")
async def get_simulation(
    slurm_job_id: int,
    user_uuid:str,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None)

    
):
    await verify_api_key(x_api_key,MNODE_API_KEY)
    user_uuid= await check_authorization(authorization,user_uuid)


    db, cursor = connect_db()

    cursor.execute(
        """
        SELECT s.*, u.uuid AS user_uuid
        FROM simulations AS s
        INNER JOIN users AS u
            ON s.user_id = u.id
        WHERE s.slurm_job_id = ? AND u.uuid = ?
        """,
        (slurm_job_id, user_uuid)
    )

    simulation = cursor.fetchone()

    if not simulation:
        db.close()
        raise HTTPException(
            status_code=404,
            detail="Simulation not found"
        )

    columns = [column[0] for column in cursor.description]
    simulation = dict(zip(columns, simulation))

    db.close()
    return simulation

@app.get("/get_active_simulations")
async def get_active_simulation(x_api_key: str = Header(default=None) ):
    await verify_api_key(x_api_key, MNODE_API_KEY)

    db, cursor = connect_db()

    try:
        cursor.execute("""
            SELECT slurm_job_id, merge_job_id
            FROM simulations
            WHERE UPPER(status) IN ('RUNNING', 'PENDING') OR UPPER(merge_status) IN ('RUNNING', 'PENDING') OR upper(simulation_status) IN('RUNNING', 'PENDING')
            ORDER BY submitted_at  ASC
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
class SimulationStatus(BaseModel):
    status: str
    simulation_status: str
    merge_status: str|None

    node_names: list[str]
    n_nodes: int

    total_elapsed_time: int
    simulation_elapsed_time: int
    merging_elapsed_time: int

    simulation_started_at: str | None = None
    simulation_finished_at: str | None = None

    merging_started_at: str | None = None
    merging_finished_at: str | None = None
    
    
@app.post("/update_simulation_status")
async def update_simulation_status_endpoint(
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

        print(f"Updated simulations: {updated_simulations}")

        return {
            "updated_simulations": updated_simulations
        }

    except Exception as e:
        db.rollback()
        print(e)

        raise HTTPException(
            status_code=500,
            detail="Failed to update simulation status."
        )

    finally:
        db.close()
        
        
class SimulationReason(BaseModel):
    slurm_job_id: int
    status: str
    reason: str | None = None

@app.post("/update_simulation_reason")
async def update_simulation_reason(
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
            db,
            cursor,
            slurm_job_id=data.slurm_job_id,
            status=data.status,
            reason=data.reason
        )
        db.commit()
        return {"message": "Simulation reason updated successfully."}

    except Exception as e:
        db.rollback()
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Failed to update simulation reason."
        )

    finally:
        db.close()
@app.get("/get_completed_simulations")
async def get_completed_simulations(
    user_id: int,
    user_uuid:str,
    job_type: str,
    parent_simulation_id: int | None = None,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None)
):

    await verify_api_key(x_api_key,FRONT_FASTAPI_API_KEY)
    user_uuid= await check_authorization(authorization,user_uuid)

    db, cursor = connect_db()

    try:
        verify_user_id(cursor, user_id, user_uuid)

        files = get_completed_user_simulation(
            db,
            cursor,
            job_type,
            user_id,
            parent_simulation_id
        )

        return {"completed_files": files}

    except HTTPException:
        raise

    except Exception as e:
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Failed to get simulation files"
        )

    finally:
        db.close()
@app.get("/get_simulation_config")
async def get_simulation_config(user_id: int,user_uuid:str, simulation_id: int,x_api_key: str = Header(default=None),
                              authorization: str | None = Header(default=None)):
    
    await verify_api_key(x_api_key,FRONT_FASTAPI_API_KEY)
    user_uuid= await check_authorization(authorization,user_uuid)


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
        

class NoiseParameters(BaseModel):
    
    simulation_id:int
    file_name:str
    current_ma:float
    live_time_s:float
    fwhm_ev:float
    fwhm_energy_kev:float
    pile_up_window_us:float
    detector_gain_kev:float
    detector_zero_offset:float
    fano_factor:float
    pair_creation_energy_ev:float
    mca_channels:int
    chunk_size:int
    number_of_buckets:int

@app.post("/insert_noise_parameters")
async def submit_noise_parameter(
    data: NoiseParameters,
    x_api_key: str = Header(default=None)
):
    if not MNODE_API_KEY or x_api_key != MNODE_API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    db, cursor = connect_db()

    try:
        insert_noise_parameters(db, cursor, data)

        db.commit()

        return {
            "status": "success",
            "simulation_id": data.simulation_id
        }

    except Exception as e:
        db.rollback()
        print(f"Noise parameter insertion failed: {e}")

        raise HTTPException(
            status_code=500,
            detail="Failed to insert noise parameters"
        )

    finally:
        db.close()

@app.get("/get_noise_config")
async def get_noise_config_endpoint(
    user_id: int,
    user_uuid:str,
    simulation_id: int,
    x_api_key: str = Header(default=None),
    
    authorization: str | None = Header(default=None)

):
    await verify_api_key(x_api_key,FRONT_FASTAPI_API_KEY)
    user_uuid= await check_authorization(authorization,user_uuid)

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
async def get_noise_spectrum(
    user_id: int,
    user_uuid:str,
    noise_simulation_id: int,
    x_api_key: str = Header(default=None),
    authorization: str | None = Header(default=None)

):
    await verify_api_key(x_api_key,FRONT_FASTAPI_API_KEY)
    
    user_uuid= await check_authorization(authorization,user_uuid)
    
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
        print(e)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve spectrum"
        )

    finally:
        db.close()
        

@app.get("/get_parent_simulation/{user_uuid}/{simulation_id}")
async def get_parent_simulation_api(
    user_uuid: str,
    simulation_id: int,
    x_api_key: str = Header(default=None)
):

    if not MNODE_API_KEY or x_api_key != MNODE_API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    db,cursor=connect_db()
    
    simulation = get_parent_simulation(
        db,cursor,
        user_uuid,
        simulation_id
    )

    if simulation is None:
        raise HTTPException(
            status_code=404,
            detail="Parent simulation not found"
        )

    return simulation