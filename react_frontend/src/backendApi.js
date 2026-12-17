// API configuration
const API_BASE = (
    import.meta.env?.VITE_API_BASE_URL ?? '/api'
).replace(/\/+$/, '');

const JOB_TYPES = new Set(['SIMULATION', 'VIS', 'NOISE']);


// API error handling
export class ApiError extends Error {
    constructor(status, detail) {
        super(
            typeof detail === 'string'
                ? detail
                : Array.isArray(detail)
                    ? detail.map(item =>
                        `${(item.loc ?? []).join('.')}: ${item.msg ?? 'Invalid value'}`
                    ).join('\n')
                    : `API request failed (${status})`
        );

        this.name = 'ApiError';
        this.status = status;
        this.detail = detail;
    }
}


// General API request function
export async function api(
    path,
    { method = 'GET', body, signal } = {}
) {
    const response = await fetch(`${API_BASE}${path}`, {
        method,
        credentials: 'include',
        signal,

        ...(body !== undefined ? {
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(body),
        } : {}),
    });

    const raw = await response.text();

    let data;

    try {
        data = raw ? JSON.parse(raw) : null;
    } catch {
        data = null;
    }

    if (!response.ok) {
        throw new ApiError(
            response.status,
            data?.detail ??
                `HTTP ${response.status}: ${response.statusText}`
        );
    }

    if (data === null) {
        throw new ApiError(
            response.status,
            'Expected JSON from FastAPI. Check the API URL or reverse proxy.'
        );
    }

    return data;
}


// Initialize user session
// Prevents duplicate session requests during React StrictMode.
let sessionRequest;

export function initializeSession() {
    if (!sessionRequest) {
        sessionRequest = api('/auth/session', {
            method: 'POST'
        }).catch(error => {
            sessionRequest = undefined;
            throw error;
        });
    }

    return sessionRequest;
}


// Validate Slurm job ID
function jobIdPath(id) {
    const value = String(id ?? '');

    if (!/^\d+$/.test(value)) {
        throw new TypeError('Expected a Slurm job ID.');
    }

    return encodeURIComponent(value);
}


// Validate job type
function requireJobType(type) {
    if (!JOB_TYPES.has(type)) {
        throw new TypeError(`Invalid job type: ${type}`);
    }
}


// Submit normal simulation
export function runSimulation({
    simulation_name,
    config,
    beam_on,
    cluster_node = 2,
    number_of_threads = 75,
    cluster_chunks_per_node,
    random_seed
}) {
    return api('/run_simulation', {
        method: 'POST',

        body: {
            simulation_name,
            config,
            beam_on,
            cluster_node,
            number_of_threads,
            cluster_chunks_per_node,
            random_seed,
        }
    });
}


// Submit visualization
export function runVisualization({
    simulation_name,
    config,
    random_seed = 42
}) {
    return api('/run_visualization', {
        method: 'POST',

        body: {
            simulation_name,
            config,
            random_seed
        }
    });
}


// Get current active simulation
export function getCurrentSimulation(
    jobType = 'SIMULATION',
    signal
) {
    requireJobType(jobType);

    const params = new URLSearchParams({
        job_type: jobType
    });

    return api(
        `/get_current_simulation?${params}`,
        { signal }
    );
}


export function getQuota(signal) {
    return api('/get_quota', { signal });
}

export function getCompletedSimulations(signal) {
    return api('/get_completed_simulations', { signal });
}

// The parent is the database ID from completed_files, separate from the Slurm ID.
export function getSimulationResult(parentSimulationId, signal) {
    if (!Number.isSafeInteger(parentSimulationId) || parentSimulationId < 1) {
        throw new TypeError('Expected a positive simulation ID.');
    }

    return api(`/get_simulation_result/${parentSimulationId}`, { signal });
}


// Retrieve completed visualization
export function getVisualization(jobId, signal) {
    return api(
        `/get_visualization/${jobIdPath(jobId)}`,
        { signal }
    );
}


// Stop simulation, visualization or noise job
export function stopSimulation(jobId) {
    return api(
        `/stop_simulation/${jobIdPath(jobId)}`,
        {
            method: 'POST'
        }
    );
}


// Apply detector noise
export function applyDetectorNoise({
    parent_simulation_id,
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
}) {
    return api('/apply_detector_noise', {
        method: 'POST',

        body: {
            parent_simulation_id,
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
            number_of_buckets,
        }
    });
}


// Monitor active jobs
// Inactive does not necessarily mean successfully completed.
export function watchJob(
    jobType,
    {
        onUpdate,
        onInactive,
        onError,
        expectedJobId = null,
        intervalMs = 4000
    } = {}
) {
    requireJobType(jobType);

    if (!Number.isFinite(intervalMs) || intervalMs < 3000) {
        throw new TypeError(
            'Poll interval must be at least 3 seconds.'
        );
    }

    const controller = new AbortController();

    let timeout;
    let last = null;

    let expected = expectedJobId == null
        ? null
        : String(expectedJobId);


    // Stop polling
    const stop = () => {
        controller.abort();
        clearTimeout(timeout);
    };


    // Request current job status
    async function poll() {
        try {
            const result = await getCurrentSimulation(
                jobType,
                controller.signal
            );

            if (controller.signal.aborted) {
                return;
            }

            const current = result.simulation;


            // Job is no longer active or a different job is active
            if (
                !result.active ||
                !current ||
                (
                    expected !== null &&
                    String(current.slurm_job_id) !== expected
                )
            ) {
                stop();

                onInactive?.({
                    last,
                    expectedJobId: expected,
                    result,
                    outcome: 'UNKNOWN'
                });

                return;
            }


            // Update current job information
            expected = String(current.slurm_job_id);
            last = current;

            onUpdate?.(current);


            // Schedule next request after current request finishes
            if (!controller.signal.aborted) {
                timeout = setTimeout(poll, intervalMs);
            }

        } catch (error) {
            if (controller.signal.aborted) {
                return;
            }

            stop();
            onError?.(error);
        }
    }


    // Start polling
    void poll();

    return stop;
}