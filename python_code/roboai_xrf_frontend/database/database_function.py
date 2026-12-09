
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import numpy as np
import jwt

FINLAND_TZ = ZoneInfo("Europe/Helsinki")
DATABASE_PATH = Path(__file__).resolve().parent / "roboai_xrf.db"
def finland_now():
    return datetime.now(FINLAND_TZ)

def insert_new_user(db,cursor,name,email,google_subid,uuid,created_at):
    cursor.execute("""
                   
                   INSERT INTO users(name,email,google_subid,uuid,created_at)
                   VALUES(?,?,?,?,?)
                   
                   """,(name,email,google_subid,uuid,created_at))
    db.commit()


def check_user_exist(cursor,google_subid):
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
    

def last_login(db,cursor,user_id,time):
    cursor.execute(
        """
        INSERT INTO loginsection(user_id,log_in_time)
        VALUES(?,?)
        
        """,(user_id,time)
        
    )
    db.commit()
    
def check_daily_quota(db,cursor,user_id,today):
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
def simulation_submitted(
    db,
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
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,?)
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

    simulation_id = cursor.lastrowid

    db.commit()

    return simulation_id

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

    simulation = cursor.fetchone()

    if simulation:
        columns = [column[0] for column in cursor.description]
        simulation = dict(zip(columns, simulation))

        return simulation

    return None
     
def update_usage_quota(
    db, cursor, user_id, today, used_seconds
):
    cursor.execute("""
        UPDATE daily_quotas
        SET used_seconds = used_seconds + ?
        WHERE user_id = ? AND date = ?
        RETURNING *
    """, (used_seconds, user_id, today))


    
    result = cursor.fetchone()
    if result:
        columns = [column[0] for column in cursor.description]
        return dict(zip(columns, result))
    
def update_status_reason(
    db, cursor, slurm_job_id, status, reason
):
    cursor.execute("""
        UPDATE simulations
        SET simulation_status = ?,
            reason = ?,
            merge_status=?
            
        WHERE slurm_job_id = ?
    """, (status, reason, status,slurm_job_id))
    db.commit()
    

def get_completed_user_simulation(
    db,
    cursor,
    job_type,
    user_id,
    parent_simulation_id=None
):
    query = """
        SELECT file_path, id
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

    return [
        {
            "file_name": Path(row[0]).name,
            "simulation_id": row[1]
        }
        for row in cursor.fetchall()
    ]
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
    
def connect_db():
    db = sqlite3.connect(DATABASE_PATH, timeout=30)
    cursor = db.cursor()

    return db, cursor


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

    row = cursor.fetchone()

    if row is None:
        return None

    columns = [col[0] for col in cursor.description]

    return dict(zip(columns, row))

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
    
    
    

def get_parent_simulation(db,cursor,user_uuid,simulation_id):
        cursor.execute(
            """
            
            SELECT s.*
            FROM simulations AS s
            INNER JOIN users AS u
            ON u.id=s.user_id
            WHERE u.uuid=? AND s.id=? AND s.job_type="SIMULATION"
            
            
            
            """,
            (user_uuid,simulation_id)
        )
        
        result=cursor.fetchone()
        if result:
            columns = [column[0] for column in cursor.description]
            return dict(zip(columns, result))
        