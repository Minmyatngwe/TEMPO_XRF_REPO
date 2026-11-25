
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

FINLAND_TZ = ZoneInfo("Europe/Helsinki")
DATABASE_PATH = Path(__file__).resolve().parent / "roboai_xrf.db"

def finland_now():
    return datetime.now(FINLAND_TZ)

def insert_new_user(db,cursor,name,email,google_subid,created_at):
    cursor.execute("""
                   
                   INSERT INTO users(name,email,google_subid,created_at)
                   VALUES(?,?,?,?)
                   
                   """,(name,email,google_subid,created_at))
    db.commit()

def check_user_exist(cursor,google_subid):
    cursor.execute("""
               SELECT id,name,email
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

def simulation_submitted(db, cursor, user_id, slurm_job_id, status):

    cursor.execute(
        """
        INSERT INTO simulations (user_id, slurm_job_id, status)
        VALUES (?, ?, ?)
        """,
        (user_id, slurm_job_id, status)
    )

    simulation_id = cursor.lastrowid

    db.commit()

    return simulation_id
def update_simulation_status(
    db,
    cursor,
    simulation_id,
    status,
    started_at,
    finished_at=None
):

    cursor.execute(
        """
        UPDATE simulations
        SET status = ?,
            started_at = ?,
            finished_at = ?
        WHERE id = ?
        """,
        (status, started_at, finished_at, simulation_id)
    )

    db.commit()
        

    




def connect_db():
    db = sqlite3.connect(DATABASE_PATH, timeout=30)
    cursor = db.cursor()

    return db, cursor