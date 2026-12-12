import sqlite3

db = sqlite3.connect("roboai_xrf_user.db")

db.execute("PRAGMA foreign_keys = ON")

cursor = db.cursor()

cursor.executescript(
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        uuid TEXT NOT NULL UNIQUE,
        name TEXT,
        email TEXT,

        role TEXT NOT NULL DEFAULT 'guest'
            CHECK(role IN ('guest', 'user', 'admin')),

        is_active INTEGER NOT NULL DEFAULT 1
            CHECK(is_active IN (0, 1)),

        created_at INTEGER NOT NULL DEFAULT (unixepoch())
    );


    CREATE TABLE IF NOT EXISTS user_identities (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        provider TEXT NOT NULL,
        issuer TEXT NOT NULL,
        provider_user_id TEXT NOT NULL,

        created_at INTEGER NOT NULL DEFAULT (unixepoch()),

        UNIQUE(provider, issuer, provider_user_id),

        FOREIGN KEY(user_id)
            REFERENCES users(id) ON DELETE CASCADE
    );


    CREATE TABLE IF NOT EXISTS user_sessions (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        session_hash TEXT NOT NULL UNIQUE,

        created_at INTEGER NOT NULL DEFAULT (unixepoch()),
        expires_at INTEGER NOT NULL,

        FOREIGN KEY(user_id)
            REFERENCES users(id) ON DELETE CASCADE
    );


    CREATE TABLE IF NOT EXISTS user_access_logs (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        ip_address TEXT,
        country_code TEXT,

        accessed_at INTEGER NOT NULL DEFAULT (unixepoch()),

        FOREIGN KEY(user_id)
            REFERENCES users(id)
    );


    CREATE TABLE IF NOT EXISTS daily_quotas (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        date TEXT NOT NULL,

        limit_seconds INTEGER NOT NULL
            CHECK(limit_seconds >= 0),

        used_seconds INTEGER NOT NULL DEFAULT 0
            CHECK(used_seconds >= 0),

        UNIQUE(user_id, date),

        FOREIGN KEY(user_id) REFERENCES users(id)
    );


    CREATE TABLE IF NOT EXISTS simulations (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,

        slurm_job_id INTEGER NOT NULL UNIQUE,
        merge_job_id INTEGER,

        job_type TEXT NOT NULL DEFAULT 'SIMULATION'
            CHECK(job_type IN ('SIMULATION', 'NOISE', 'VIS')),

        parent_simulation_id INTEGER,

        merge_status TEXT,
        simulation_status TEXT NOT NULL,
        status TEXT,

        submitted_at INTEGER NOT NULL DEFAULT (unixepoch()),

        simulation_started_at INTEGER,
        simulation_finished_at INTEGER,

        merging_started_at INTEGER,
        merging_finished_at INTEGER,

        simulation_elapsed_time INTEGER NOT NULL DEFAULT 0,
        merging_elapsed_time INTEGER NOT NULL DEFAULT 0,
        total_elapsed_time INTEGER NOT NULL DEFAULT 0,

        beam_on INTEGER NOT NULL,
        cpus INTEGER NOT NULL,
        n_nodes INTEGER NOT NULL,
        node_names TEXT NOT NULL,
        random_seed INTEGER NOT NULL,

        file_path TEXT NOT NULL,
        shards_count INTEGER NOT NULL,

        partition TEXT NOT NULL,
        Reason TEXT,

        FOREIGN KEY(user_id) REFERENCES users(id),

        FOREIGN KEY(parent_simulation_id)
            REFERENCES simulations(id)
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

    
    """
)




db.commit()
db.close()