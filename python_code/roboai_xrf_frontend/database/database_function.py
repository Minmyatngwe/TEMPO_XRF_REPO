
import hashlib
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from dotenv import load_dotenv
from fastapi import HTTPException

from database.limit import USER_LIMITS

load_dotenv()
SESSION_LIFETIME = int(os.environ["SESSION_LIFETIME"])
FINLAND_TZ = ZoneInfo("Europe/Helsinki")
DATABASE_PATH = Path(__file__).resolve().parent / "roboai_xrf_user.db"


# Connection and common helpers


def connect_db():
    db = sqlite3.connect(DATABASE_PATH, timeout=30)
    cursor = db.cursor()

    return db, cursor


def finland_now():
    return datetime.now(FINLAND_TZ)


def fetch_one_dict(cursor) -> dict | None:
    row = cursor.fetchone()
    if row is None:
        return None
    columns = [column[0] for column in cursor.description]
    return dict(zip(columns, row))


# User sessions and SDK tokens


def create_guest_new_session(cursor):

    user_uuid = uuid.uuid4().hex

    cursor.execute(
        """
        INSERT INTO users (uuid)
        VALUES (?)
        """,
        (user_uuid,)
    )

    user_id = cursor.lastrowid

    session_token = secrets.token_urlsafe(32)

    session_hash = hashlib.sha256(
        session_token.encode("utf-8")
    ).hexdigest()

    cursor.execute(
        """
        INSERT INTO user_sessions (
            user_id,
            session_hash,
            expires_at
        )
        VALUES (?, ?, unixepoch() + ?)
        """,
        (user_id, session_hash, SESSION_LIFETIME)
    )

    return session_token


def get_user_session(cursor, session_token):

    if not session_token:
        return None

    session_hash = hashlib.sha256(
        session_token.encode("utf-8")
    ).hexdigest()

    cursor.execute(
        """
        SELECT u.*
        FROM users AS u
        INNER JOIN user_sessions AS s
            ON u.id = s.user_id

        WHERE s.session_hash = ?
            AND s.expires_at > unixepoch()
            AND u.is_active = 1
        """,
        (session_hash,)
    )

    return fetch_one_dict(cursor)


def get_user_by_uuid(cursor, user_uuid: str) -> dict:
    cursor.execute(
        "SELECT * FROM users WHERE uuid = ?",
        (user_uuid,)
    )
    user = fetch_one_dict(cursor)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def generate_api_token(db, cursor, user_id, name, expires_day):

    api_token=secrets.token_urlsafe(32)

    token_hash=hashlib.sha256(api_token.encode("utf-8")).hexdigest()

    created_date=finland_now()
    expires_date=created_date+timedelta(days=expires_day)

    cursor.execute("""

    INSERT INTO api_tokens(user_id,name,token_hash,created_at,expires_at)

    VALUES(?,?,?,?,?)

    """,(user_id,name,token_hash,created_date.isoformat(),expires_date.isoformat())
    )
    db.commit()

    return api_token


def verify_token(cursor, api_token: str) -> dict:
    token_hash = hashlib.sha256(
        api_token.encode("utf-8")
    ).hexdigest()

    cursor.execute(
        """
        SELECT u.*
        FROM api_tokens AS t
        INNER JOIN users AS u ON t.user_id = u.id
        WHERE t.token_hash = ?
        AND t.revoked_at IS NULL
        AND t.expires_at > CURRENT_TIMESTAMP
        """,
        (token_hash,)
    )

    user = cursor.fetchone()

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired API token"
        )

    columns = [column[0] for column in cursor.description]
    user = dict(zip(columns, user))

    cursor.execute(
        """
        UPDATE api_tokens
        SET last_used_at = CURRENT_TIMESTAMP
        WHERE token_hash = ?
        """,
        (token_hash,)
    )

    return user


# Computation quota


def get_or_create_daily_quota(cursor, user, date):

    user_id = user["id"]

    limit_seconds = USER_LIMITS[user["role"]]["daily_seconds"]

    cursor.execute(
        """
        INSERT INTO daily_quotas (
            user_id,
            date,
            limit_seconds
        )
        VALUES (?, ?, ?)

        ON CONFLICT(user_id, date)
        DO NOTHING
        """,
        (user_id, date, limit_seconds)
    )

    cursor.execute(
        """
        SELECT *
        FROM daily_quotas
        WHERE user_id = ? AND date = ?
        """,
        (user_id, date)
    )

    return fetch_one_dict(cursor)



def get_quota(cursor, user_uuid: str):

    cursor.execute(
        """
        SELECT
            users.id,
            users.role,
            daily_quotas.limit_seconds,
            daily_quotas.used_seconds
        FROM users
        INNER JOIN daily_quotas
            ON users.id = daily_quotas.user_id
        WHERE users.uuid = ?
            AND daily_quotas.date = ?
            AND users.is_active=1
        """,
        (user_uuid, finland_now().date().isoformat())
    )

    return fetch_one_dict(cursor)


def update_usage_quota(
    db, cursor, user_id, today, used_seconds
):
    cursor.execute("""
        UPDATE daily_quotas
        SET used_seconds = used_seconds + ?
        WHERE user_id = ? AND date = ?
        RETURNING *
    """, (used_seconds, user_id, today))

    return fetch_one_dict(cursor)


# Job registration and lookup


def simulation_submitted(
    cursor,
    user_id,
    slurm_job_id,
    merge_job_id,
    merge_status,
    simulation_status,
    submitted_at,
    random_seed,
    beam_on,
    cpus,
    n_nodes,
    node_names,
    file_path,
    shards_count,
    partition,
    job_type,
    parent_simulation_id
):
    cursor.execute("""
        INSERT INTO simulations (
            user_id,
            slurm_job_id,
            merge_job_id,
            merge_status,
            simulation_status,
            submitted_at,
            random_seed,
            beam_on,
            cpus,
            n_nodes,
            node_names,
            file_path,
            shards_count,
            partition,
            job_type,
            parent_simulation_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        slurm_job_id,
        merge_job_id,
        merge_status,
        simulation_status,
        submitted_at,
        random_seed,
        beam_on,
        cpus,
        n_nodes,
        node_names,
        file_path,
        shards_count,
        partition,
        job_type,
        parent_simulation_id
    ))

    return cursor.lastrowid



def is_job_running(cursor, job_id):
    cursor.execute("""
        SELECT *
        FROM simulations
        WHERE slurm_job_id = ?
            AND (
                UPPER(status) IN ('PENDING', 'RUNNING', 'MERGING')
                OR UPPER(simulation_status) IN ('PENDING', 'RUNNING')
                OR UPPER(merge_status) IN ('PENDING', 'RUNNING')
            )
    """, (job_id,))

    return fetch_one_dict(cursor)

def is_simulation_running(
    cursor,
    user_uuid,
    job_type="SIMULATION"
):
    cursor.execute("""
        SELECT s.*
        FROM simulations AS s
        INNER JOIN users AS u
            ON s.user_id = u.id
        WHERE u.uuid = ?
            AND s.job_type = ?
            AND (
                UPPER(s.status) IN ('PENDING', 'RUNNING', 'MERGING')
                OR UPPER(s.simulation_status) IN ('PENDING', 'RUNNING')
                OR UPPER(s.merge_status) IN ('PENDING', 'RUNNING')
            )
        ORDER BY s.id DESC
        LIMIT 1
    """, (user_uuid, job_type))

    return fetch_one_dict(cursor)
def check_simulation_ownership(
    cursor,
    user_uuid,
    job_id=None,
    simulation_id=None
):
    if (job_id is None) == (simulation_id is None):
        raise ValueError(
            "Provide either job_id or simulation_id, but not both"
        )

    query = """
        SELECT s.*
        FROM simulations AS s
        INNER JOIN users AS u
            ON u.id = s.user_id
        WHERE u.uuid = ?
    """

    params = [user_uuid]

    if job_id is not None:
        query += " AND s.slurm_job_id = ?"
        params.append(job_id)

    elif simulation_id is not None:
        query += " AND s.id = ?"
        params.append(simulation_id)

    cursor.execute(query, params)

    return fetch_one_dict(cursor)


def get_parent_simulation(cursor, parent_simulation_id, user_uuid):

    cursor.execute(
        """
        SELECT s.*
        FROM simulations AS s
        INNER JOIN users AS u
            ON s.user_id = u.id
        WHERE s.id = ?
            AND u.uuid = ?
            AND s.job_type = 'SIMULATION'
        """,
        (parent_simulation_id, user_uuid)
    )

    return fetch_one_dict(cursor)


def update_simulation_status(
    db,
    cursor,
    job_id,
    status,
    simulation_status,
    merge_status,
    node_names,
    n_nodes,

    simulation_elapsed_time,
    merging_elapsed_time,
    total_elapsed_time,

    simulation_started_at,
    simulation_finished_at,
    merging_started_at,
    merging_finished_at
):

    cursor.execute("""
        UPDATE simulations
        SET status = ?,
            simulation_status = ?,
            merge_status = ?,
            node_names = ?,
            n_nodes = ?,
            simulation_elapsed_time = ?,
            merging_elapsed_time = ?,
            total_elapsed_time = ?,
            simulation_started_at = ?,
            simulation_finished_at = ?,
            merging_started_at = ?,
            merging_finished_at = ?
        WHERE slurm_job_id = ?
        RETURNING *
    """, (
        status,
        simulation_status,
        merge_status,
        node_names,
        n_nodes,
        simulation_elapsed_time,
        merging_elapsed_time,
        total_elapsed_time,
        simulation_started_at,
        simulation_finished_at,
        merging_started_at,
        merging_finished_at,
        job_id
    ))

    return fetch_one_dict(cursor)


def get_noise_files_by_parent_id(
    cursor,
    parent_simulation_id
):
    cursor.execute(
        """
        SELECT file_path
        FROM simulations
        WHERE parent_simulation_id = ?
            AND job_type = 'NOISE'
            AND status = 'COMPLETED'
        ORDER BY id DESC
        """,
        (parent_simulation_id,)
    )

    return [
        Path(row[0])
        for row in cursor.fetchall()
    ]

def update_status_reason(cursor, slurm_job_id, status, reason):
    """Legacy status callback. Preserve NULL merge status for jobs without merging."""
    cursor.execute(
        """
        UPDATE simulations
        SET simulation_status = ?,
            reason = ?,
            merge_status = CASE WHEN merge_job_id IS NULL THEN NULL ELSE ? END
        WHERE slurm_job_id = ?
        """,
        (status, reason, status, slurm_job_id),
    )


def set_simulation_reason(cursor, slurm_job_id, reason):
    """Record a reason without changing the state reported by Slurm."""
    cursor.execute(
        "UPDATE simulations SET reason = ? WHERE slurm_job_id = ?",
        (reason, slurm_job_id),
    )


# Result metadata and noise parameters


def get_completed_user_simulation(
    db,
    cursor,
    user_id,
    job_type="SIMULATION",
    parent_simulation_id=None,
    include_file_path=False
):
    query = """
        SELECT
            id,
            slurm_job_id,
            file_path,
            job_type,
            status,
            parent_simulation_id,
            beam_on,
            submitted_at,
            total_elapsed_time
        FROM simulations
        WHERE user_id = ?
            AND status = 'COMPLETED'
            AND job_type = ?
    """

    params = [user_id, job_type]

    if parent_simulation_id is not None:
        query += " AND parent_simulation_id = ?"
        params.append(parent_simulation_id)

    query += " ORDER BY id DESC"

    cursor.execute(query, params)

    simulations = []

    for row in cursor.fetchall():

        simulation = {
            "simulation_id": row[0],
            "slurm_job_id": row[1],
            "file_name": Path(row[2]).name,
            "job_type": row[3],
            "status": row[4],
            "parent_simulation_id": row[5],
            "beam_on": row[6],
            "submitted_at": row[7],
            "total_elapsed_time": row[8]
        }

        if include_file_path:
            simulation["file_path"] = row[2]

        simulations.append(simulation)

    return simulations    
def insert_noise_parameters(
    db,
    cursor,
    data
):
    cursor.execute(
        """
        INSERT INTO noise_parameters (
            simulation_id,
            file_name,
            current_ma,
            live_time_s,
            fwhm_ev,
            fwhm_energy_kev,
            pile_up_window_us,
            detector_gain_kev,
            detector_zero_offset,
            fano_factor,
            pair_creation_energy_ev,
            mca_channels,
            chunk_size,
            number_of_buckets
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.simulation_id,
            data.file_name,
            data.current_ma,
            data.live_time_s,
            data.fwhm_ev,
            data.fwhm_energy_kev,
            data.pile_up_window_us,
            data.detector_gain_kev,
            data.detector_zero_offset,
            data.fano_factor,
            data.pair_creation_energy_ev,
            data.mca_channels,
            data.chunk_size,
            data.number_of_buckets
        )
    )


def get_noise_config(db, cursor, user_id, simulation_id):

    cursor.execute(
        """
        SELECT n.*
        FROM noise_parameters AS n
        INNER JOIN simulations AS s
            ON n.simulation_id = s.id
        WHERE s.user_id = ?
            AND s.id = ?
            AND s.job_type = 'NOISE'
            AND s.status = 'COMPLETED'
        """,
        (user_id, simulation_id)
    )

    return fetch_one_dict(cursor)


# Legacy functions — retained until external callers and old schema are checked


def insert_new_user(db, cursor, name, email, google_subid, uuid, created_at):
    cursor.execute("""

                   INSERT INTO users(name,email,google_subid,uuid,created_at)
                   VALUES(?,?,?,?,?)

                   """,(name,email,google_subid,uuid,created_at))
    db.commit()


def check_user_exist(cursor, google_subid):
    cursor.execute("""
               SELECT id,name,role,email,google_subid,uuid
               FROM users
               WHERE google_subid=?

               """,(google_subid,))
    user=cursor.fetchone()
    if user:
        return True,user

    else:
        return False,None


def last_login(db, cursor, user_id, time):
    cursor.execute(
        """
        INSERT INTO loginsection(user_id,log_in_time)
        VALUES(?,?)

        """,(user_id,time)

    )
    db.commit()


def check_daily_quota(db, cursor, user_id, today):
    try:
        cursor.execute(
            """
            INSERT INTO daily_quotas
            (user_id,date,limit_seconds)
            VALUES(?,?,?)
            ON CONFLICT(user_id,date)
            DO UPDATE SET
            used_seconds = used_seconds + excluded.used_seconds

            """,(user_id,today,10800)

        )
        db.commit()
    except sqlite3.IntegrityError:
        pass

    cursor.execute(
        """
        SELECT limit_seconds,used_seconds,reserved_seconds
        FROM daily_quotas
        WHERE user_id=? AND date=?
        """,(user_id,today)

    )

    return cursor.fetchone()


def get_latest_simulation_by_user(cursor, user_id):
    cursor.execute("""
        SELECT *
        FROM simulations
        WHERE user_id = ?
        AND UPPER(status) IN ('RUNNING', 'PENDING', 'MERGING')
        ORDER BY submitted_at DESC
        LIMIT 1
    """, (user_id,))

    return cursor.fetchone()


def get_simulation_config_path(db, cursor, user_id: int, simulation_id: int):
    cursor.execute(
        """
        SELECT file_path
        FROM simulations
        WHERE user_id = ? AND id = ?
        """,
        (user_id, simulation_id)
    )

    row = cursor.fetchone()

    if row is None:
        raise ValueError("Simulation could not be found")

    return Path(row[0]) / "config.json"


def get_spectrum_value(db, cursor, user_id, noise_simulation_id):

    cursor.execute(
        """
        SELECT file_path
        FROM simulations
        WHERE id = ?
            AND user_id = ?
            AND job_type = 'NOISE'
            AND status = 'COMPLETED'
        """,
        (noise_simulation_id, user_id)
    )

    row = cursor.fetchone()

    if row is None:
        raise ValueError("Noise simulation not found")

    file_path = Path(row[0]) / "spectrum.npz"

    with np.load(file_path, allow_pickle=False) as data:
        return {
            key: data[key].tolist()
            for key in data.files
        }
