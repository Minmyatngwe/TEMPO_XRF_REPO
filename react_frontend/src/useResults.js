import { useCallback, useEffect, useState } from 'react';
import {
    applyDetectorNoise, getCompletedSimulations, getQuota, getSimulationResult,
    initializeSession, watchJob
} from './backendApi.js';
import { readSpectrum } from './results.js';

// The session, main view and sidebar have separate React roots.
export function refreshQuota() {
    window.dispatchEvent(new Event('xrf-refresh-quota'));
}

export function simulationInactive(jobId) {
    refreshQuota();
    window.dispatchEvent(new CustomEvent('xrf-simulation-inactive', { detail: jobId }));
}

// Abort obsolete reads and never expose another parent's data while switching.
function useSessionRead(load, key, revision) {
    const [attempt, setAttempt] = useState(0);
    const refresh = useCallback(() => setAttempt(n => n + 1), []);
    const [state, setState] = useState({ loading: true, data: null, error: null });
    useEffect(() => {
        if (key === null) return;
        const controller = new AbortController();
        const { signal } = controller;

        async function read() {
            setState(prev => ({ key, loading: true, data: prev.key === key ? prev.data : null }));
            try {
                await initializeSession();
                if (signal.aborted) return;
                const data = await load(signal, key);
                if (!signal.aborted) setState({ key, data, loading: false });
            } catch (error) {
                if (!signal.aborted) setState({ key, error: error.message, loading: false });
            }
        }

        void read();
        return () => controller.abort();
    }, [load, key, revision, attempt]);

    if (state.key !== key) return { loading: key !== null, data: null, error: null, refresh };
    return { ...state, refresh };
}

async function loadQuota(signal) {
    const quota = await getQuota(signal);
    if (![quota.limit_seconds, quota.used_seconds, quota.remaining_seconds]
        .every(value => Number.isSafeInteger(value) && value >= 0)) {
        throw new Error('Invalid quota response.');
    }
    return quota;
}

/**
 * @returns {{ data: { limit_seconds: number, used_seconds: number, remaining_seconds: number } | null,
 *   error: string | null, loading: boolean, refresh: () => void }}
 */
export function useQuota() {
    const quota = useSessionRead(loadQuota);
    useEffect(() => {
        window.addEventListener('xrf-refresh-quota', quota.refresh);
        return () => window.removeEventListener('xrf-refresh-quota', quota.refresh);
    }, [quota.refresh]);
    return quota;
}

async function loadRuns(signal) {
    const { completed_files } = await getCompletedSimulations(signal);
    if (!Array.isArray(completed_files) ||
        !completed_files.every(run => Number.isSafeInteger(run?.simulation_id) && run.simulation_id > 0)) {
        throw new Error('Invalid completed simulations response.');
    }
    return completed_files;
}

export function useCompletedSimulations() {
    const history = useSessionRead(loadRuns);
    const [selection, setSelection] = useState({});
    const runs = history.data ?? [];

    useEffect(() => {
        const onInactive = event => {
            setSelection(previous => ({ ...previous, job: String(event.detail) }));
            history.refresh();
        };
        window.addEventListener('xrf-simulation-inactive', onInactive);
        return () => window.removeEventListener('xrf-simulation-inactive', onInactive);
    }, [history.refresh]);

    const completed = runs.find(r => String(r.slurm_job_id) === selection.job);
    const run = completed ?? runs.find(r => r.simulation_id === selection.id) ?? runs[0];
    const missingJob = !history.loading && !history.error && !completed && selection.job;
    return { ...history, runs, run, missingJob, select: id => setSelection({ id }) };
}

async function loadSpectra(signal, simulationId) {
    const { spectra } = await getSimulationResult(simulationId, signal);
    if (!Array.isArray(spectra)) throw new Error('Invalid simulation result response.');
    return spectra.map(readSpectrum);
}

export function useSpectra(simulationId, finished) {
    const revision = finished?.parentId === simulationId ? finished : null;
    return useSessionRead(loadSpectra, simulationId, revision);
}

// The backend allows one active NOISE job per user, independent of SIMULATION.
// Watch across view changes and reload results only for the affected parent.
export function useDetectorNoise() {
    const [watch, setWatch] = useState({});
    const [status, setStatus] = useState({ busy: true });
    const [finished, setFinished] = useState(null);

    useEffect(() => {
        let cancelled = false;
        let stop;
        let parentId = watch.parentId;
        function failed(error) {
            if (!cancelled) setStatus({ busy: true, retry: true, message: error.message });
        }

        async function start() {
            try {
                await initializeSession();
                if (cancelled) return;
                stop = watchJob('NOISE', {
                    expectedJobId: watch.jobId,
                    onUpdate(job) {
                        parentId = job.parent_simulation_id ?? parentId;
                        const progress = Number.isFinite(job.completed_percentage)
                            ? ` · ${Math.round(job.completed_percentage * 100)}%` : '';
                        setStatus({
                            busy: true,
                            message: `Detector noise job ${job.slurm_job_id} · ${job.status || 'Active'}${progress}`
                        });
                    },
                    onInactive({ result }) {
                        if (parentId) {
                            setFinished({ parentId, name: watch.name });
                            refreshQuota();
                        }
                        if (result.active) setWatch({});
                        else setStatus({});
                    },
                    onError: failed
                });
            } catch (error) {
                failed(error);
            }
        }

        // Let the cluster register newly submitted jobs before the first poll.
        const timer = setTimeout(start, watch.jobId ? 4000 : 0);
        return () => {
            cancelled = true;
            clearTimeout(timer);
            stop?.();
        };
    }, [watch]);

    async function submit(payload) {
        if (status.busy) return;
        setStatus({ busy: true, message: 'Submitting detector noise job…' });
        try {
            const response = await applyDetectorNoise(payload);
            if (!response?.job_id) throw new Error('Missing detector noise job ID.');
            setStatus({ busy: true, message: `Detector noise job ${response.job_id} submitted` });
            setWatch({ jobId: response.job_id, parentId: payload.parent_simulation_id, name: payload.file_name });
        } catch (error) {
            // Check for a running job before retrying an ambiguous submission.
            const retry = !error.status || error.status >= 500 || error.status === 409;
            setStatus({
                busy: retry, retry, message: error.message,
                pending: error.status === 409 ? {} :
                    { parentId: payload.parent_simulation_id, name: payload.file_name }
            });
            if (error.status === 403) refreshQuota();
        }
    }

    function check() {
        setStatus({ busy: true, message: 'Checking detector noise job…' });
        setWatch(status.pending ?? { ...watch });
    }

    return { ...status, finished, submit, check };
}