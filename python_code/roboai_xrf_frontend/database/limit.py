from fastapi import HTTPException

USER_LIMITS = {
    "guest": {
        "daily_seconds": 5400,
        "max_nodes": 2,
        "max_threads": 75,
        "max_chunks_per_node": 50,
        "max_beam_on": 100000000
        
    },
    "user": {
        "daily_seconds": 10800,
        "max_nodes": 2,
        "max_threads": 75,
        "max_chunks_per_node": 50,
        "max_beam_on": 3_000_000_000
    },
    "admin": {
        "daily_seconds": 10800,
        "max_nodes": 20,
        "max_threads": 79,
        "max_chunks_per_node": 50,
        "max_beam_on": 3_000_000_000
    }
}

def check_user_simulation_limits(user, data):

    limits = USER_LIMITS[user["role"]]

    if data.cluster_node > limits["max_nodes"]:
        raise HTTPException(
            status_code=403,
            detail="Node limit exceeded"
        )

    if data.number_of_threads > limits["max_threads"]:
        raise HTTPException(
            status_code=403,
            detail="Thread limit exceeded"
        )

    if data.cluster_chunks_per_node > limits["max_chunks_per_node"]:
        raise HTTPException(
            status_code=403,
            detail="Chunk limit exceeded"
        )

    if data.beam_on > limits["max_beam_on"]:
        raise HTTPException(
            status_code=403,
            detail="Primary photon limit exceeded"
        )