import sqlite3

db=sqlite3.connect("roboai_xrf.db")

cursor=db.cursor()
cursor.executescript(
    """
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        google_subid TEXT NOT NULL,
        created_at  TEXT NOT NULL
        
    );
    
    
    CREATE TABLE IF NOT EXISTS loginsection(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        log_in_time TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
        
    );
    
    CREATE TABLE IF NOT EXISTS daily_quotas(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        
        date TEXT NOT NULL,
        limit_seconds INTEGER NOT NULL,
        used_seconds INTEGER NOT NULL DEFAULT 0,
        reserved_seconds INTEGER NOT NULL DEFAULT 0,
        UNIQUE(user_id,date),
        FOREIGN KEY (user_id) REFERENCES users(id)
        
    );

    CREATE TABLE IF NOT EXISTS  simulations(
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        slurm_job_id INTEGER NOT NULL,
        status TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id)

    )
    
    """
    
)
db.commit()
db.close()

