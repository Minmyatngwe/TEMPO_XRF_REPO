import sqlite3

db=sqlite3.connect("roboai_xrf.db")

cursor=db.cursor()
cursor.executescript(
    """
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',

        google_subid TEXT NOT NULL,
        uuid TEXT NOT NULL,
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
        UNIQUE(user_id,date),
        FOREIGN KEY (user_id) REFERENCES users(id)
        
    );

CREATE TABLE IF NOT EXISTS simulations (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,

    slurm_job_id INTEGER NOT NULL UNIQUE,
    merge_job_id INTEGER,

    job_type TEXT NOT NULL DEFAULT 'SIMULATION'
        CHECK (job_type IN ('SIMULATION', 'NOISE', 'VIS')),

    parent_simulation_id INTEGER,

    merge_status TEXT,
    simulation_status TEXT NOT NULL,
    status TEXT,

    submitted_at TEXT NOT NULL,
    simulation_started_at TEXT,
    simulation_finished_at TEXT,
    merging_started_at TEXT,
    merging_finished_at TEXT,

    simulation_elapsed_time TEXT,
    merging_elapsed_time TEXT,
    total_elapsed_time TEXT,

    beam_on INTEGER NOT NULL,
    cpus INTEGER NOT NULL,
    n_nodes INTEGER NOT NULL,
    node_names TEXT NOT NULL,
    random_seed INT NOT NULL,

    file_path TEXT NOT NULL,
    shards_count INTEGER NOT NULL,

    partition TEXT NOT NULL,
    Reason TEXT,

    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (parent_simulation_id) REFERENCES simulations(id)
    );    
    
    
    CREATE TABLE IF NOT EXISTS noise_parameters (
    simulation_id INTEGER PRIMARY KEY,

    file_name TEXT NOT NULL,

    current_ma REAL NOT NULL,
    live_time_s REAL NOT NULL,
    fwhm_ev REAL NOT NULL,
    fwhm_energy_kev REAL NOT NULL,
    pile_up_window_us REAL NOT NULL,
    detector_gain_kev REAL NOT NULL,
    detector_zero_offset REAL NOT NULL,
    fano_factor REAL NOT NULL,
    pair_creation_energy_ev REAL NOT NULL,

    mca_channels INTEGER NOT NULL,
    chunk_size INTEGER NOT NULL,
    number_of_buckets INTEGER NOT NULL,

    FOREIGN KEY (simulation_id)
        REFERENCES simulations(id)
        ON DELETE CASCADE
);


    CREATE TABLE IF NOT EXISTS api_tokens(
        
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        token_hash TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        revoked_at TEXT DEFAULT NULL,
        last_used_at TEXT DEFAULT NULL,
        
        FOREIGN KEY(user_id) REFERENCES users(id) 
        
    )
    """
    
)
db.commit()
db.close()


"""
    ALTER TABLE simulations
    ADD COLUMN job_type TEXT NOT NULL DEFAULT 'SIMULATION'
    CHECK (job_type IN ('SIMULATION','NOISE','VIS'));

"""