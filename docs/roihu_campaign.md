# Roihu: first 850 campaign parameters

For the complete Windows SSH/certificate setup, VS Code connection, transfer,
dependency installation and troubleshooting history, start with
[Roihu setup from scratch](roihu_setup_from_scratch.md). This page focuses on
campaign operations. Status below reflects the last user-reported checkpoint
on 11 November 2026, not a live scheduler query.

This is a separate deployment under project `project_2020793`. It does not
change the management cluster or frontend path. The project and installations
are under `/projappl/project_2020793/tempo_xrf`; results live under
`/scratch/project_2020793/tempo_xrf`. Scratch has a reported 250 GB project quota
and 180-day cleanup policy; export completed results elsewhere for retention.

## Verified setup

User-reported Roihu jobs: Geant4 build 2978097, XRF build 2978936, patched
Geant4/XRF rebuild 2979639, passing 1,000-primary smoke 2980022. The required
Geant4 11.4.2 modification skips null `tmpSecondaries[kk]` pointers before the
gamma directional-splitting loop dereferences them. An unmodified installation
crashed in that routine (smoke 2979259; native debugger 2979323).

The runtime is `python-data/3.12-14.10` plus `.venv_roihu` using system site
packages. Python imports and native transport passed. This is not evidence of
physical detectability, geometry validity, or numerical convergence.

## Stage 1: worker benchmark

Submit from the Roihu login terminal:

```bash
sbatch /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/cluster_jobs/roihu_benchmark.sbatch
```

This requests 32 CPUs, 16 GiB and 15 minutes in `test`. It runs the first
parameter at 8, 16 and 32 threads, with three 1M-primary repetitions each.
Independent output folders retain configurations, macros, logs, ROOT files and
timings. Benchmark events never enter production results. Timing excludes
Python source preparation and ROOT validation, and the first parameter need
not represent other compositions or geometries. The script prints a compact
summary on success. For a partially finished benchmark, run
`roihu_benchmark_report.py` with its scratch benchmark directory to summarize
available success markers. A timeout does not establish a performance winner.

User-reported completed benchmark 2980467 (three 1M-primary repetitions per
count) measured:

| Workers | Median transport time (s) | Primaries/s | ROOT bytes per 1M primaries |
| --- | ---: | ---: | ---: |
| 8 | 9.317 | 107,331.0 | 64,866 |
| 16 | 5.494 | 182,005.4 | 69,854 |
| 32 | 3.496 | 286,013.6 | 79,072 |

32 is the fastest tested per-case setting, not the most core-efficient or a
proven optimum above 32 workers. The campaign was subsequently frozen with
32 workers and maximum four concurrent cases. Production-policy pilot
2980674_0 completed in 19m41s: its first 250M batch reached 0.422055% relative
SE, and the pooled 500M reached 0.30028%, meeting the 0.4% target. It published
`campaign_first850/results/row_000000.h5` and was excluded from later waves.

Use measured timing, ROOT sizes, project quota and billing-unit availability
to choose workers/concurrency and the scope of a production pilot. The 850-case
nominal worst-case budget is 2.55 trillion primaries. Source generation,
reduction, HDF5 output and differing materials add overhead not measured by a
single transport benchmark.

## Stage 2: prepare; do not automatically submit

Load the same module/venv and export the deployment paths:

```bash
module load python-data/3.12-14.10
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
export TEMPO_XRF_GEANT4_SETUP=/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh
source "$TEMPO_XRF_GEANT4_SETUP"
source "$TEMPO_XRF_REPO/.venv_roihu/bin/activate"
export PYTHONPATH="$TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}"
export MPLBACKEND=Agg
```

Call `roihu_campaign.py prepare --campaign-dir NEW_DIRECTORY --workers N`,
replacing `NEW_DIRECTORY` with a new scratch campaign directory and `N` with
the measured choice. `--count` defaults to 850 and `--concurrency` to 4.
Preparation reads exactly the first 850 CSV data records (not the first 850
physical text lines), preserving all numeric strings, simulation IDs and
composition fields. It does not regenerate sampling and submits no jobs.
Check that IDs are 0–849 in this dataset, and inspect the saved `plan.json` and
`run.sbatch`. Source CSV, frozen inputs, Python sources, simulator binary,
Geant4 processes library and Python package versions are recorded or hashed.
Workers reject implementation or environment drift.

The criterion is the existing total-spectrum per-primary relative SE over
0–81.92 keV (8,192 channels at 0.01 keV), not per-element ROI precision. Defaults
are 250M primaries per batch, 0.4% target and a hard 3B-primary cap per case.
The original loop could exceed its nominal cap by one batch; this runner does
not. Nondefault event budgets must divide exactly and should be used only for
an explicitly separate bounded validation campaign.

## Stage 3: pilot, then submission-limited production waves

Use Slurm's `--test-only` on the generated script to validate scheduling without
submission. The completed pilot used `--array=0%1`. Preparation refuses an
existing destination; use its existing plan to resume rather than preparing
over it. Workers never submit nested jobs.

The attempted remaining array `--array=1-849%4` was rejected during its
test-only check with `AssocMaxSubmitJobLimit`, so no full array was submitted.
The user's `small` association reported `MaxSubmitJobs=200` and `MaxJobs=100`.
All pending/running array elements count toward 200; `%4` only limits execution.

With an empty queue, the following first wave was submitted as **2994127**:

```bash
sbatch --test-only --array=1-200%4 /scratch/project_2020793/tempo_xrf/campaign_first850/run.sbatch &&
sbatch --array=1-200%4 /scratch/project_2020793/tempo_xrf/campaign_first850/run.sbatch
```

Its last reported state was indices 1–4 running and 5–200 pending with
`JobArrayTaskLimit`, the expected four-case throttle. Future waves are
201–400, 401–600, 601–800 and 801–849; they were not reported submitted.
Wait for the previous wave to finish before releasing another full wave in
this workflow. Do not pre-submit dependent waves: they still count toward the
submission limit. Separate overlapping `%4` arrays also have separate throttles.

Each case receives the benchmark-selected CPU count, 32 GiB and a 72-hour limit
in `small`. Concurrency is bounded by the saved array `%` limit. A one-event
fresh preflight checks each configuration before production. Recognized fatal
configuration errors get `rejected.json` and no HDF5; unclassified failures,
segfaults and infrastructure problems fail their task. Never count a rejected
configuration as a successful simulation.

Each independent production batch receives different seeds, runs in its own
directory, and is accepted only after clean simulator exit, ROOT validation and
statistical reduction. Resume rechecks accepted ROOT hashes and reuses only
success-marked batches. Interrupted attempts remain preserved and are not
counted. Completed cases publish one HDF5 under `results/row_NNNNNN.h5` after
all batch rows are copied with correctly offset primary IDs. The HDF5 retains
the original simulation ID, shard label, parameters and compiled configuration.
There are no concurrent writers to a shared shard HDF5. Root files are retained
alongside HDF5, increasing storage use; there is no automatic output deletion.

`completed=True` means the case finished its requested stopping policy, not
that it met precision. Read `precision_met` and `stop_reason` (`target_met` or
`photon_cap`) separately. A capped case retains its data and is explicitly not
reported as a precision pass.

Run `roihu_campaign.py report --campaign-dir DIRECTORY` to write compact CSV
and JSON summaries. Reported complete results must match their checksums.
Not-started/failed cases remain `not_completed`; rejected inputs remain
`configuration_rejected`. A timeout can be resumed by resubmitting the same
array index under the unchanged plan. Do not edit package versions, the binary,
library or hashed Python sources after freezing a campaign.

## Local verification

Eight stdlib tests in [test_roihu_campaign.py](../tests/test_roihu_campaign.py)
cover exact row selection, immutable inputs, seed independence, event-level
variance pooling, HDF5 rebasing/publication, cap flags, corruption rejection and
interrupted worker recovery. These use small synthetic ROOT files and do not
submit Slurm jobs. The first live production-policy case passed as reported
above; native production for every configuration and a full-campaign
runtime/storage budget remain unverified. A passing pilot does not validate
all 850 cases.
