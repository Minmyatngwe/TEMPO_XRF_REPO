# Automatic photon budgets for every campaign case

`Campaign/run_worker.py --adaptive` now measures and chooses a photon count
separately for each simulation. It does not need the learned budget model or a
count such as 23.8M copied from another geometry.

Each case starts with **5M primary photons**. The worker measures relative Monte
Carlo standard error (RSE) in the required peak windows and estimates

```text
N_required = max_over_required_windows[ceil(N_so_far * (RSE_measured / RSE_target)^2)]
additional_photons = max(0, N_required - N_so_far)
```

For example, 10% error after 5M photons projects 20M total for a 5% target.
The worker adds independent batches, pooling the pilot photons into the final
spectrum. Top-ups include a 20% margin, are limited to at most four times the
current total per batch, and are checked again after each batch. Sparse or
nonpositive windows receive exploratory batches rather than an invented count.
Projections require at least 100 signal-contributing primary histories and
RSE at most 20%; unknown requirements are saved as null/blank, never as the cap.

The default target is 5% numerical uncertainty in automatic alpha-line net ROIs
for elements at or above **1 wt% of the whole sample**. Traces are monitored and
retained. This is the same sideband-subtracted, primary-event statistic described
in [the pilot guide](pilot_runs.md); it does not guarantee physical peak visibility.
The adaptive rule is a precision heuristic, not a sequential confidence guarantee.

The row's `beam_on` becomes its **maximum**, normally 150M, rather than a fixed
instruction to spend 150M. `--max-events` can impose a smaller additional cap.
To allow a case beyond 150M, increase its manifest `beam_on` cap; the
`--max-events` option limits that cap rather than raising it.
The worker stops on required precision, the event cap, or the batch limit
(default eight). Cases that exhaust their cap remain in the dataset with their
composition and quality flags. A finite, supported projection beyond the cap is
reported without clipping it; an unresolved requirement stays unknown.

## Run the current campaign

The provided launcher uses the working Python 3.11 venv and sources the shared
Geant4 environment. It allocates one node with the benchmarked 80 workers for each
array task. Batches run inside that allocation without nested Slurm submissions.

The current full-geometry manifest `Campaign/sampled_test.parquet` contains 221
cases in shards 0, 1 and 2. All 221 configurations passed the worker's mapping
preflight. This is the existing sample set, not a newly generated design covering
every proposed range.

Preview the compiled source/config for three cases without running Geant4:

```bash
MPLCONFIGDIR=/tmp/tempo-pilot-matplotlib .venv/bin/python Campaign/run_worker.py \
  --adaptive --manifest Campaign/sampled_test.parquet \
  --output-dir Campaign/adaptive_preview --shard-id 0 --prepare-only
```

Launch the existing 221-case manifest:

```bash
mkdir -p Campaign/logs
sbatch Campaign/submit_adaptive.sh
```

The default output is `Campaign/adaptive_outputs_full_geometry/`, separate from
previous fixed-budget results. The default array runs up to three shards at
once. The absolute worst case is 221 × 150M = **33.15 billion primaries**;
individual cases stop earlier when they converge. The implementation check runs
only two private cases and does not launch this full campaign.

For the older 10,000-case manifest (100 shards), explicitly choose that input and
its corresponding array, using a new output directory:

```bash
XRF_MANIFEST=/srv/cluster/TEMPO_XRF_REPO/Campaign/sampled_parameters_10000.parquet \
XRF_OUTPUT_DIR=/srv/cluster/TEMPO_XRF_REPO/Campaign/adaptive_outputs_10000 \
  sbatch --array=0-99%3 Campaign/submit_adaptive.sh
```

That manifest varies a smaller set of geometry fields. The explicit
focal/window/elevation export is mapped with the existing validated study
builder, including windows, source filters, angles, detector dimensions and
housing materials. Pure `G4_` sample keys are normalized without dropping traces
or the supplied density. Ambiguous older polar-angle exports and unsupported
detector-filter fields are rejected rather than silently ignored.

## All-node execution

`cluster_jobs/adaptive_dispatch.py` prepares one case per array task so that free
nodes take the next pending case. On 2026-10-30 all 20 debug-partition nodes were
verified idle, with 80 logical CPUs and sufficient memory per node. The prepared
campaign is `Campaign/adaptive_all_nodes_20261030/`: 221 tasks with concurrency
20, exclusive nodes, 80 workers per node, and the existing per-case adaptive
photon settings. Only routing changes; the original manifest and all physical
inputs are preserved and checked. Source/binary hashes are verified on each
node before a case starts. The new dispatch tests passed.

The authorized campaign was submitted as array **31418**. Its task 0 completed
at **75,626,357 photons**, with required precision met and an estimated requirement
of **62,082,654**. The other tasks failed before Geant4 started: the shared venv
points to `/usr/bin/python3.11`, absent on the other 19 compute nodes.

An offline shared copy of the working Python runtime is now stored under
`runtime/python311/` in this campaign. It uses the existing venv packages and a
matching SQLite library for node-04-002. All 19 affected nodes passed imports and
source-spectrum generation. The dispatcher retains its launch interpreter when
starting the worker. `campaign_plan.initial.json` preserves the original plan;
the amended plan records this bootstrap repair and its hashes. Numerical worker
code, binary and physical inputs are unchanged.

Retry array **31643**, launched with `run_shared_runtime.sbatch`, completed tasks
**1--220** on all **20 nodes**, preserving task 0. Report job **31644**, using
`report_shared_runtime.sbatch`, completed and combined case CSVs into
`photon_budgets.csv` and `campaign_summary.json`. The obsolete report job 31419
was cancelled.
Missing/incomplete cases retain empty counts and an explicit status. These job
IDs are also saved in `submission.json`; do not resubmit the array to monitor it.

## Results

Each shard updates `photon_budgets_00000.csv` (and the corresponding shard number)
after every completed case. It contains:

- simulation ID;
- actual total primary count;
- unclamped estimated required count, blank if unknown;
- whether required precision passed;
- stopping reason and quality flags.

Each case also saves `photon_budget.json`, frozen inputs, every batch's seed pair,
success marker, log and ROOT output. A merged `simulation.root` contains all
successful pilot and top-up detections, with event IDs offset by the full primary
counts. Split descendants remain correlated in the error calculation.

HDF5 adaptive schema `random_xrf_adaptive_v1` stores `beam_on` as the **actual
count**, `requested_beam_on` as the original cap, the full budget report,
`precision_met`, quality flags, raw channel yields/errors, all composition labels
and the complete merged ROOT bytes. `completed=True` means execution and storage
finished; consult `precision_met` separately. Fixed-budget execution remains
available by omitting `--adaptive`.

Partial shards resume only with identical inputs, binary and photon policy.
Completed batches are verified and reused. Incomplete unmarked batches need
inspection; they are not silently rerun. Failed batches never enter the published
case spectrum, and a shard is finalized only after every case is stored.

## Verification

```bash
MPLCONFIGDIR=/tmp/tempo-pilot-matplotlib .venv/bin/python -m unittest -v \
  tests.test_adaptive_photons tests.test_pilot_run tests.test_pilot_campaign \
  tests.test_budget_model tests.test_response_pipeline
```

The tests cover top-ups, sparse windows, projections beyond caps, primary-event
covariance, seed independence, resume behavior, failed batches, actual HDF5 counts,
embedded ROOT payloads and retention of weak cases and trace labels.

Management validation on 2026-10-30: all 49 focused checks passed. The full suite
ran 83 tests with one unrelated frontend stop-control fixture error remaining
(`test_stop_clears_state`, missing `stop_geant4_live` after `_tqdm_output` access).
The response-pipeline tests now load the actual `Campaign/run_worker.py` rather
than the missing historical `Campaign_50M` copy.

Slurm job **31416** ran the complete worker on two private cases, each with a
5M pilot and 10M maximum. The clear case stopped at **5M**, with a projected
requirement of 1,569,992 and largest required ROI RSE **2.80%**. The weak,
housing-obstructed case received a second 5M batch, stopped at **10M**, and kept
its composition with budget-exhausted/unresolved/geometry-review flags. Its
required count remained unknown. Both cases were embedded in a finalized HDF5,
and ROOT payload checksums and all seed pairs were verified. Total cost was 15M
primaries. Evidence: `Campaign/adaptive_worker_validation/verification.json`;
CSV: `results/photon_budgets_00000.csv` beneath that directory.

The full 221-case campaign has completed. The 2026-11-02 review found **71**
cases meeting the required 5% target and **150** stopping at the 150M cap.
Of those capped cases, **28** have finite total projections above the cap
(182.6M--2.28B) and **122** have unknown requirements. The campaign simulated
25.362B primaries, saving 23.49% against fixed 150M per case. The all-node run
took 1h 26m 47s. All 221 HDF5s, 1,050 batch ROOT checksums, embedded ROOT
checksums, composition labels and merge records passed verification. **41**
cases have a geometry flag, including four numerical passes; they need physical
review. Full evidence, joined Parquet/CSV and category subsets are under
`Campaign/adaptive_all_nodes_20261030/review_20261102/`.

The dispatcher has three passing tests, including retention of the shared
interpreter. Read
[the plain-language explanation](adaptive_campaign_explained.md) for the purpose,
development steps and interpretation of the results.
