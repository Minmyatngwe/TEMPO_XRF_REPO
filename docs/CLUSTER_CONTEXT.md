# TEMPO XRF cluster context

Last updated: 2026-11-22

22 November user-supplied Roihu snapshots show 1,428/7,919 completed cases
(1,277 precision passes), five rejections, 6,486 unfinished and zero invalid
markers. Two `xrf-screen-*` jobs were running, 98 pending for priority, with two
fresh event counters and no stale snapshots. Subsequent accounting lists recent
cases ending COMPLETED/0:0 after roughly 4--13 hours queued, often 8--28 minutes
executing, with some much longer cases. An earlier COMPLETED-only query returned
no rows; that did not establish a failure and is superseded by the actual records.
The user requested faster execution. The already existing grouped launcher can
reuse this campaign's frozen plan and current worker, retaining an allocation
across 39--40 assigned rows instead of requesting a new allocation per case.
The prepared transition uses 200 tasks capped at 100 concurrent, 32 CPUs/32 GiB
and 72 hours per task, the same inputs/physics/seeds/policy and existing scratch
target. Completed cases are verified/skipped and validated batches reused.
The old foreground controller and all its allocations must stop before submission;
per-case locks are not a replacement for avoiding overlapping launchers. No
remote stop/submission or speedup measurement has been performed. See
`roihu_grouped_campaign.md` for transfer, guarded scheduling check/submission,
monitoring and subset retries. The dated transfer archive contains only the
existing launcher, guide and checksums; no hashed worker or binary is replaced.

Earlier confirmed user report (19 November): the guarded storage switch printed
`Storage switch complete`. Quotas afterward were projappl **9.4G/15G**,
62K/150K files, and scratch **14G/250G**, 18K/500K files. The user also supplied
new queued `xrf-screen-*` requests, including 3229030--3229040 for unfinished
rows around 303--343, consistent with resuming the existing campaign after
storage recovery. These are user-observed results, not direct remote tool runs.
The logical folder remains
`/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params`,
now linked to `/scratch/project_2020793/roihu_results_8k_params`. Existing plan,
completed cases, batch records and physics stay intact; no fresh preparation is
needed. Use the same logical path for controller resume and progress viewing.
Job starts and fresh counters were later reported on 22 November as recorded above.
Keep the active scratch target; the old project-side duplicate has been removed
by the user's guarded switch. Monitor future scratch growth; 250G has not been
proven sufficient for the whole campaign.

The user subsequently reported the scratch copy/checksum verification done.
This is a user confirmation, not a remotely observed rsync transcript. The next
instructions recheck the copy, pre-create a temporary project-side symlink,
rename the original folder to a duplicate backup, install the link at the exact
original path, compare the frozen plan through the link and only then remove the
verified duplicate to release projappl quota. A synthetic shell check passed for
successful path/data preservation and refusal to mutate/delete mismatched copies.
Resume must use the existing plan (`--resume`, no CSV or fresh preparation), with
unchanged implementation hashes. No actual remote switch/deletion/resume has yet
been observed or executed by the assistant.

The subsequent `csc-workspaces` report confirms `/projappl/project_2020793`
at **17G/15G**, 79K/150K files, versus empty scratch **0/250G**, 0/500K files
(180-day cleanup). Home is 5.3G/15G. This is a byte-quota failure, not inode
exhaustion. Proposed recovery copies the stopped campaign to
`/scratch/project_2020793/roihu_results_8k_params`, checks contents with a
checksum dry-run, then preserves the exact project-side campaign path as a
directory symlink before freeing the verified old project-side copy. The target
is outside the previously deleted `/scratch/project_2020793/tempo_xrf` tree.
No remote copy, link switch, deletion or restart has been observed/performed.
The 250G capacity is sufficient for the currently reported total project usage,
but has not been established sufficient for all future 7,919-case raw outputs.
Retain the current plan and successful batches; do not prepare another fresh run
or bypass hashes to recover from this capacity failure.

Confirmed failure on 19 November: row 283's worker log contains repeated
`OSError: [Errno 122] Disk quota exceeded` while writing
`results/row_000283-bf2sf_ke.h5.partial` at 08:21:10 (timestamp as logged).
That worker then exited 139; the controller's fail-fast cleanup explains the
concurrent interrupted attempts. Its later replacement 3226819 was queued and
then revoked. The earlier priority waits after resubmission were real snapshots
but did not explain the original storage failure. Do not simply restart again
while the quota issue remains. Completed HDF5 files and validated ROOT batches
must be retained; the failed partial HDF5 is not a published result.
`csc-workspaces` was requested to distinguish byte/file quotas and available
scratch capacity; its subsequently supplied values are recorded above.
The user previously chose a visible project-side Campaign
folder. A potential recovery is verified copying to suitable larger storage and
preserving that exact project-side path with a directory symlink, so frozen
absolute batch/result paths keep working. Alternatively the project quota can
be increased. No remote migration, deletion, quota change or restart is authorized
by a tool action here or has been performed by the assistant; choose the storage
recovery after the quota report. Existing plans/workers/physics remain unchanged.

Latest user report on 19 November: `squeue -h -u "$USER" -o "%T %R"`
returned no rows on login4. This supersedes the earlier 100-pending snapshot:
there are no active/queued jobs visible for that user in the queried cluster.
The view still reported 244 completed cases, so queue disappearance must not be
treated as campaign completion. Controller exit and recent Slurm accounting /
worker logs need diagnosis before another restart. The foreground controller's
existing fail-fast policy cancels its remaining requests after one worker error;
this is a possible explanation, not an established cause. No remote cancellation
or restart was performed by the assistant for this report.

On 19 November the user supplied a progress snapshot reporting 244 completed
cases (227 precision passes, 17 completed without reaching the target), plus
eight partial-batch counters all about two hours old. A subsequent queue query
showed 100 PENDING (Priority), none running. Row 118's log shows its previous
step 3215367.0 killed/cancelled by signal, followed by replacement job 3226809
queued for resources. The supplied log does not identify the sender/cause of
that kill. Row 118 retains eight validated batches (2B primaries); its unfinished
batch 8 will be rerun when allocated. These are user-supplied snapshots, not
direct remote observations or result checksum audits.
The file-only viewer had misleadingly retained the phase name "Transport" and
prioritized old low-index counters over fresh higher-index counters. The viewer
now labels old counters "Stale counter snapshot" / "Last recorded batch",
removes their live-rate estimate, counts recent versus stale counters separately
from scheduler states, and prioritizes recent counters / initializing cases.
Nine offline view tests passed, including stale-label/rate and ordering checks.
Only the standalone viewer needs replacing/restarting on Roihu. The frozen
simulation worker, plan, physics, results and controller do not change.

The user prepared all 7,919 cases under their chosen actual output name
`/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params`.
They then supplied a live row-8 batch log (event 12,500,000 starting), establishing
production activity. `BIAS.GEN.06` zero accumulated free-flight weight warnings
were present; this warning also appeared in earlier local configuration tests
and remains a scientific validation limitation (see `GEANT4_REVIEW.md`).
The user wants the Roihu terminal to show the local campaign's progress bars
and pooled statistics rather than the controller's interleaved raw Geant4 logs.
`cluster_jobs/roihu_progress.py` now provides a standalone read-only view to open
in a second tmux window, without restarting or modifying the running campaign.
It reads the existing binary's completed-event `batch_*/progress.json` counters
and the worker's per-case pooled statistics. It never estimates completion from
event IDs, opens ROOT/HDF5, submits/cancels jobs or changes frozen worker code.
Seven offline tests passed for actual-counter selection, retries/stale counters,
pooled-statistic display, final-state counts, observed rates and view-only exit.
It has not yet been observed on live Roihu. See `docs/roihu_screen_run.md`.

The user then explicitly chose output under the visible Roihu repository's
`Campaign/`, and confirmed deletion of **everything** under
`/scratch/project_2020793/tempo_xrf`, including earlier campaigns. The current
instructions therefore copy and byte-verify the generated 7,919-case CSV to
`/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_new_parameters_20261118.csv`,
prepare a fresh campaign plan there, and only then remove
that exact scratch tree once XRF jobs have stopped. They resume the newly
prepared plan with 32 workers and concurrency 100. This is a fresh run and
deliberately discards the old scratch results; it is not a relocation/resume of
old batches with embedded absolute paths. The existing uploaded controller
already accepts these paths; no code update, re-upload or rebuild is needed.
No remote deletion or restart has been performed by the assistant. Preserve the
original generated CSV first; do not substitute the repository's local-assignment
CSV, which describes different configurations. See `docs/roihu_screen_run.md`.

On 18 November the user reported successful recompilation of the transferred
local `physicsList.cpp` on Roihu: srun job 3188916 compiled that file, linked
`sim` and ended with `[100%] Built target sim`. Their association query again
confirmed `small`: MaxJobs=100, MaxSubmitJobs=200. Production activity was later
reported as recorded above. The extracted bundle is under
`/projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117`.
The user then reported `screen: command not found` on `roihu-cpu-login4`.
CSC explicitly documents that screen is unavailable on Roihu and recommends
tmux. `docs/roihu_screen_run.md` now uses tmux with Ctrl+B,D detach and
same-login-node reattachment. The controller already works in either multiplexer;
no code, binary rebuild or replacement of the user's uploaded script is needed
for this correction. The original 17 November archive is retained as transferred;
a separate 18 November archive carries corrected instructions and the same code.

The user subsequently requested cancellation instructions for Roihu array
3138711, installation of the current local 400 eV electron-cut implementation,
and one foreground script in `screen` controlling several concurrent cases.
`roihu_screen_run.py` now provides that entry point using bounded per-case `srun`
allocations and the unchanged existing campaign worker. It displays native and
worker logs, supports cancellation and verified resume, and requires a fresh
campaign after rebuilding. It records source/binary audit indicators and adds
C++ source hashes to the worker-verified plan. The old campaign/results are not
imported into the new physics version. A transfer bundle contains the controller,
the complete local `physicsList.cpp` and instructions in `docs/roihu_screen_run.md`.
Offline tests cover concurrency, output, cancellation, failures and resume.
No remote jobs were cancelled or submitted, and no Roihu source/binary was changed
by the assistant. Earlier production-status snapshots below are historical.

The user chose final-only data combination, after both local and CSC campaigns
finish. `campaign_data.py` prepares a checksum-verified final Roihu export and
copies closed local/Roihu clean event groups into a new combined dataset. It
requires every Roihu case to be completed or explicitly rejected, refuses
duplicate IDs/incomplete groups and preserves source provenance. Six offline
tests passed, including the existing HDF5-to-ROOT noise bridge. No production
data has been transferred or merged. See `docs/roihu_local_final_merge.md`.

Compatibility review confirmed the core event schema in closed local
`shard_0.h5` and matched all three campaign factory definitions against the
original Roihu transfer. A physical-implementation difference still needs
verification: current local source/binary adds sample electron special cuts
at 400 eV, absent from the original Roihu source archive. Current local
`build/sim` links `G4UserSpecialCuts`, while the old `build_cluster/sim` does not;
the active shard script uses `build/sim`. This does not identify every historical
case's binary or prove an effect on the intended spectra. Roihu-side audit and
paired validation are outstanding. Structural merging does not certify physics
equivalence; combined manifests retain `physics_compatibility=not_verified`.

The user subsequently reported array 3138711 ramping from 24 to 51 running
tasks (149 pending), then 2,275 completed-case success markers on 17 November.
These are user-reported snapshots, not current queue observations or a checksum
audit. `roihu_inspect_results.py` provides a separate portable status/single-case
inspection and spectrum export, with optional all-completed-HDF5 checksum
verification. Four offline synthetic-result tests passed. No frozen worker or
active output was changed. See `docs/roihu_result_inspection.md`.

User-reported Roihu generation 3136346 completed with 7,919 new parameters after
45,000 candidates, ending at about 1,205 seconds. A valid 7,919-case plan was
prepared as `generated_3136346/simulation_campaign_be3a96798b8b`, but its full
`0-7918%7919` scheduling check failed with `Invalid job array specification`;
no simulation submission followed. The exact live array limit was not queried.
`roihu_grouped_campaign.sbatch` now offers a separate 200-task launcher with
fixed-stride case assignments, reusing that frozen plan and its existing worker.
Four offline shell tests verified all 7,919 indices exactly once, retry mapping,
case-error handling and signal exits. The user subsequently reported a successful
grouped scheduling check (3138682), then actual submission as array **3138711**.
The check estimated a start on 17 November at 13:25:58 with 32 CPUs per task;
this was an estimate, not observed execution. All 7,919 cases are assigned to
the 200 tasks. A subsequent user-supplied task-0 log showed
`START lane=0 row=0 total_cases=7919` and two configuration-build message pairs,
consistent with preflight and first production-batch preparation. Those initial
messages did not establish completion. The later marker-count snapshot above
has not yet been checksum-audited by the assistant.
See `docs/roihu_grouped_campaign.md`. Local campaign inputs and runs were not changed.

Separate Roihu parameter generation is prepared in `cluster_jobs/roihu_sampling.py`
and `roihu_sampling.sbatch`, with `roihu_parallel_sampling.py` for evaluation.
It snapshots the existing 3,517 local-assigned CSV rows, generates fresh
candidates in a private directory, removes exact physical matches and allocates
new IDs after the exclusions. The updated batch defaults to 45,000 candidates,
seed 43 and 32 CPUs/64 GiB; worker count follows `SLURM_CPUS_PER_TASK`. One global
LHS and original parent-side RNG order are retained, with deterministic spectrum
and thickness work mapped to spawned processes and results collected in order.
It leaves local execution and frozen Roihu campaigns unchanged. Nine offline
tests passed, including actual serial/two-process CSV equality on 64 candidates
and spooled launcher/resource propagation. No Roihu generation or simulation job
was submitted and sampling speed/memory on Roihu is unbenchmarked. See
`docs/roihu_sampling.md` for transfer, generation, exclusions and bounded follow-on
simulation steps. The original single-process transfer archive remains separate.

For the complete Roihu deployment from Windows SSH/certificate setup through
installation, patching and production submission, see
[`roihu_setup_from_scratch.md`](roihu_setup_from_scratch.md). The following
Roihu status is based on the latest user-supplied terminal output, not direct
live access from management.

Roihu staging (2026-11-10): `cluster_jobs/roihu_smoke.sbatch` submits an
isolated 1,000-primary, two-worker transport check under `project_2020793`.
`roihu_smoke.py` reuses the three geometry/material/tube factories from
`Campaign/old_run_cluster.py` without executing its campaign loop, retains the
same world and physics defaults, records source/CSV hashes and explicit seeds,
and checks the ROOT schema, event-ID bounds and weights before writing a
smoke-only success marker. Outputs stay in a fresh scratch directory; there is
no campaign HDF5 publication or change to the management/front-end launch path.
The first unpatched Roihu test (2979259) segfaulted, and native GDB job 2979323
located the failure in gamma `G4EmBiasingManager::ApplyDirectionalSplitting`.
The user supplied the existing required null-secondary guard. After applying it
to the private Roihu Geant4 11.4.2 source and rebuilding (2979639), the repeated
1,000-primary test 2980022 completed with exit 0:0 and valid ROOT output. These
are user-reported Roihu results, not runs observed directly from management.
Scientific convergence and geometry validity remain unverified by this check.

User-reported benchmark 2980467 completed all nine 1M-primary trials on the
first CSV row. Three-repetition median transport times were 9.317s (8 workers),
5.494s (16), and 3.496s (32), respectively 107,331/182,005/286,014 primaries/s.
32 workers is the fastest tested per-case choice; it is not an established
optimum or the best core-efficiency choice. Production-policy pilot 2980674_0
then completed in 19m41s: 250M primaries reached 0.422055% relative spectrum SE;
500M reached 0.30028%, meeting the 0.4% target. Its per-case HDF5 was saved.
Different compositions/geometry and postprocessing may have different costs.

`roihu_campaign.py` now prepares an immutable first-850-row manifest and a
case-per-task `small` array, requiring an explicit benchmark-selected worker
count. It retains the old campaign factories, physics defaults, 250M-primary
batches and 0.4% total-spectrum-yield SE target, but enforces the stated 3B cap
without the old `<=` loop's extra 250M batch. It does not substitute the separate
ROI-based adaptive rule. Each case has a one-event nonpublishing preflight,
isolated output directories, distinct seeds, hashed resumable batch markers,
and an atomically published per-case HDF5 with primary IDs rebased between
batches. Capped results are explicitly not precision passes. Recognized fatal
configuration errors are reported separately without HDF5; infrastructure
failures fail the affected task. Reports do not label missing cases complete.
No management or frontend execution defaults change. The full remaining array
1–849 was rejected during `--test-only` by `AssocMaxSubmitJobLimit`. The user's
`small` association reported MaxSubmitJobs=200 and MaxJobs=100. The first
production wave, indices 1–200 with throttle four, was submitted as 2994127;
last output showed four running tasks and 196 pending behind JobArrayTaskLimit.
Later waves 201–400, 401–600, 601–800 and 801–849 were not reported submitted;
they must respect the active task limit and not overlap their per-array
concurrency throttles. Eight offline tests cover CSV freezing, statistical
pooling, seed independence, HDF5 rebasing, cap status, corruption rejection and
interrupted-run resume. See `docs/roihu_campaign.md` for the staged workflow.

`Campaign/run_pipeline.sh` still runs `sampling.py`, extracts its existing CSV
subset, then calls `old_run_cluster.py`. The campaign launcher now calls
`Campaign/geant4_preflight.py` once after the first compile for each configuration,
before submitting any production batches. The preflight copies the compiled JSON
unchanged and uses the same macro writer, source spectrum and
`cluster_jobs/run_shard.sbatch` launcher. An isolated `srun` in `debug` requests
one node, two workers, 16 GiB and five minutes to run one primary; a ten-minute
client timeout includes queue waiting. Geant4 setup and success-marker rules
are inherited from the production shard launcher. Sampling, densities, geometry,
physics, production event/worker/node counts and the pipeline script are unchanged.

On restart, `old_run_cluster.py` checks each row's existing HDF5 group before
building the configuration or running preflight. A `completed=True` group is
skipped only when its saved `parameter_json` matches the current CSV row (JSON
object key order and automatically exported `Unnamed: ...` CSV index columns
do not matter). This preserves completed results and avoids
duplicate HDF5 groups when `run_pipeline.sh` starts again from the first row.
Changed inputs, missing saved parameters and incomplete HDF5 groups stop before
submitting jobs for that case; no existing group is overwritten or deleted.
Cases without an HDF5 group follow the normal preflight and production path.

Each invocation writes a fresh
`simulation_batch_fix_density/simulation_<id>/preflight/attempt-*/` directory with
the copied config, macro, full `geant4_preflight.log`, `preflight_status.json`, and
the shard's isolated outputs. `preflight/preflight_status.json` records the latest
attempt; previous attempts are retained and never reused as validation. The status
includes input hashes, seeds, the command and shard result. Preflight events are
never pooled or written into production HDF5 results. A confirmed fatal `em2037`
or a recognized material/geometry configuration exception skips that configuration
and its HDF5 writing, then continues to the next CSV row. Slurm/library/dataset
errors, timeouts, missing outputs and unclassified failures stop the campaign as
infrastructure errors instead of rejecting a material. Interrupts terminate the
preflight process group. Passing preflight does not establish physical realism,
detectable peaks, complete geometry clearance or long-run reliability.

Offline tests in `tests/test_geant4_preflight.py` exercise the actual shard script
with a fake scheduler/simulator and the campaign loop with temporary ROOT/HDF5
files. No live Slurm jobs or campaign restart were performed for this change.

The campaign worker now has an explicit `--adaptive` mode using
`cluster_jobs/adaptive_photons.py`. Each case starts at 5M photons and measures
primary-event ROI uncertainty, pools independent top-ups, and stops at its target
or cap. It runs inside the existing allocation (no nested Slurm jobs). The row's
`beam_on` is the maximum; adaptive HDF5 `beam_on` records the actual total, with
`requested_beam_on` retaining the cap. Weak cases keep labels and quality flags.
Per-shard CSVs expose the resulting requirements and counts. `submit_adaptive.sh`
uses the good venv, shared Geant4 and benchmarked 80 workers. See
[`adaptive_campaign.md`](adaptive_campaign.md) for execution and resume details.
Slurm job 31416 verified the complete worker: a clear case stopped at 5M; a weak
case pooled two 5M batches, hit its 10M test cap and retained its labels/flags.
Embedded ROOT checksums and seed independence passed. All 221 rows in the current
explicit-geometry manifest passed input mapping checks, and the full launcher
passed Slurm's test-only scheduling check without submitting the campaign.
For all-node scheduling, `adaptive_dispatch.py` freezes the source manifest and
base config, reroutes one case per array task, and checks implementation hashes
before each worker starts. The 221-task, 20-node campaign is prepared under
`Campaign/adaptive_all_nodes_20261030/`. Node discovery verified all 20 nodes idle.
The authorized campaign was submitted as array 31418. Task 0 completed at
75,626,357 photons with required precision met (estimated requirement 62,082,654).
The other tasks failed before transport because the venv's system Python 3.11
target is absent on the other 19 nodes. A private, offline shared Python runtime
under the campaign's `runtime/python311/` preserves the existing cp311 packages;
it includes matching SQLite for node-04-002. All 19 affected nodes passed imports
and source-spectrum generation with this runtime. The dispatcher now retains
`sys.executable` for its child worker. Only bootstrap code and the recorded
runtime hashes changed; physical inputs and numerical worker code did not.
Retry array 31643 completed tasks 1--220, preserving task 0, on all 20 nodes.
The all-node run took 1h 26m 47s on 2026-10-31, finishing at 17:46:15 Helsinki
time. Report job 31644 completed and wrote `photon_budgets.csv` plus
`campaign_summary.json`; the obsolete report 31419 was cancelled. All 221 cases
are finalized: 71 met the 5% required-window target; 150 hit their 150M cap.
Of the capped cases, 28 have finite projections (182.6M--2.28B total) and 122
remain unknown. The campaign used 25,362,171,236 primaries, 23.49% fewer than
fixed 150M for every case. There are 41 distinct geometry-flagged cases,
including four numerical passes. Numerical convergence does not validate geometry.
The 2026-11-02 review verified every HDF5, all 1,050 batch ROOT checksums,
221 embedded ROOT payload checksums, unique seed pairs, merge records and labels.
Detailed results and joined input/result Parquet are under
`Campaign/adaptive_all_nodes_20261030/review_20261102/`; start with
`results_review.md` and `case_review.parquet`. Submission IDs,
original/amended plans and preflight evidence are
saved in the campaign directory. See
[`adaptive_campaign_explained.md`](adaptive_campaign_explained.md) for a simple
explanation of the work and its statistical limits.

Read this file before changing the frontend-to-cluster execution path. Keep it
current when cluster behavior, deployment paths, or verified assumptions change.
For the complete implementation history, file-by-file change explanation,
operations guide, output layout, and validation record, see
[`CLUSTER_IMPLEMENTATION.md`](CLUSTER_IMPLEMENTATION.md).

The standalone [`pilot_run.py`](../cluster_jobs/pilot_run.py) command now accepts
a compiled run directory and runs one five-million-primary pilot by default.
It reuses the validated runner with `publish=False`, snapshots inputs in a new
`pilot_runs/` directory, and reports event-based, sideband-subtracted ROI
uncertainties and projected photon budgets. `--adaptive` explicitly enables
top-ups with distinct batch seeds and a total photon/batch cap. It does not
change frontend defaults, campaign manifests, or campaign HDF5 completion.
Pilot preflight also warns when the primary centre line intersects the detector
housing's outer envelope, and records checked/unsupported geometry status in the
plan. This conservative warning does not validate full finite-beam clearance.
An explicit `--stop-on major` policy can require only automatic ROIs for elements
at or above a configurable whole-sample mass fraction (default 1 wt%), while
retaining and flagging every monitored trace. The default remains all ROIs.
`pilot_campaign.py` prepares and runs isolated coverage subsets from existing
exported campaign rows, records geometry exclusions, hashes compiled inputs, and
updates a study summary after each capped case. Its saved plan defines the node,
per-case budget and stopping policy; it does not change production manifests or
HDF5 results. The prepared six-case study starts at 5M and caps each case at 25M
(150M total maximum), using the major stopping policy.
See [`pilot_runs.md`](pilot_runs.md) for commands, output schema and limitations.

`photon_budget.py` now fits and queries an offline, configuration-to-photon-count
model. It reuses completed event-level ROI statistics, groups repeated physical
inputs, separates training/calibration/test groups, and abstains outside its
supported domain. Numeric recommendations use an empirical upper margin; weak
references are never assigned their photon caps as training targets. The model
checks the binary and relevant Python hashes for calibration drift.
`budget_sweep.py` adds isolated detector calibration cases with bounded Slurm
concurrency, distinct seeds and non-publishing results. The saved 24-case sweep
completed 120M photons. Input-only prediction submits no jobs; explicit `validate
--run` executes a hashed, prepared independent confirmation plan. See
[`photon_budgets.md`](photon_budgets.md) for scope, counts and validation evidence.
Model v4 issued 17 recommendations on 64 held-out groups; 16 covered their
reference variance estimates. Four fresh-seed confirmations (jobs 31330--31333)
all met the 5% required-ROI target at 2M/4.1M/20M/49.6M photons, with no logged
overlap warnings. The estimator has partial domain coverage and does not
establish physical detectability.

## Execution path

The quantitative-run path is:

1. `python_code/roboai_xrf_frontend/components/run_page.py` collects run and
   cluster settings and calls `RoboAiXrfSimulation.start_run()`.
2. `roboaixrf/main.py` writes `run.mac`, removes an older published
   `simulation.root`, and starts `cluster_jobs/ui_cluster_run.py`.
3. The cluster controller creates an immutable run directory below the compiled
   frontend run and submits `cluster_jobs/run_cluster.sbatch` as a throttled Slurm
   job array. Distributed UI runs automatically recommend chunks per selected
   node from the saved event total, selected-node count, worker count, and
   representative timing from matching completed runs. A completed queue-depth
   benchmark for the same configuration, workers, selected nodes, and comparable
   event scale (within 2x) takes precedence and supplies its measured winner
   directly. A conservative fallback
   is used until such evidence exists; heuristic Automatic is capped at eight
   chunks per node, while a 1--32 manual override remains available. The array
   concurrency limit equals the selected-node count. Each array element requests
   one exclusive node, so a node that finishes can receive the next pending chunk
   instead of waiting for the slowest original assignment.
4. Each array element starts one `run_shard.sbatch` process. Every chunk has its
   own folder, event count, random seeds, macro, viewer-output path, and
   `simulation.root`. The shared repository path is passed explicitly because
   Slurm executes a spool copy of the batch script.
5. `geant4_code/build/sim` reads the shard config/macro. The macro controls
   `/run/numberOfThreads`, `/random/setSeeds`, and `/run/beamOn`.
6. A shard writes `success.json` only after Geant4 exits zero and its ROOT output
   exists. `cluster_jobs/combine_shards.py` accepts only success-marked shards,
   copies `MyTree` rows, and offsets shard-local `EventId` values into a single
   contiguous event space.
7. A complete merge is published as the frontend run's `simulation.root`. If any
   shard fails, successful shards may be retained in a non-published combined
   artifact, but a partial result is never exposed as the completed UI result.

## Reported cluster inventory

- Management/login host: `mnode@mnode-01` (`192.168.10.3`).
- Shared repository: `/srv/cluster/TEMPO_XRF_REPO`, previously branch `front`.
- The original verified compute set was `node-01-[001-004]` and
  `node-02-[001-004]` (eight total). On 2026-10-27 Slurm reported all 20
  registered nodes, through `node-05-004`, as `IDLE`. Live discovery includes
  registered nodes regardless of state, so every new session still requires a
  readiness check with `sinfo`.
- Each node: 40 physical cores and 80 logical CPUs with Hyper-Threading. Nineteen
  nodes reported 191544 MiB to Slurm on 2026-10-27; `node-03-003` reported
  257064 MiB. Reported topology is two sockets, 20 physical cores per socket,
  and two hardware threads per core.
- Per-node job memory request: `--mem=185000`.
- The `debug` partition is now configured with `DefMemPerCPU=4500` and
  `MaxMemPerNode=185000`. TEMPO XRF's explicit `--mem=185000` takes precedence
  over that default, so both 40- and 80-worker runs request 185000 MiB per node.
- Rocky Linux 9.8; Slurm 26.05.4; Geant4 11.4.2 with multithreading.
- Compute nodes reportedly use configless Slurm through
  `--conf-server=192.168.10.3:6817`, with `slurmd -Z` in the latest setup.
- Shared NFS root: `/srv/cluster`.
- Shared Geant4: `/srv/cluster/software/geant4-11.4.2`.
- Simulation executable: `geant4_code/build/sim`.
- Frontend: `python_code/roboai_xrf_frontend`.
- Verified management virtualenv: `/srv/cluster/TEMPO_XRF_REPO/.venv`
  (Python 3.11).

## Laptop verification

The cluster implementation was saved locally as commit `f5217f5` on branch
`cluster-eight-node-2026-10-12`, based on upstream `front` commit `a623fc9`.
The custom files are present locally:

- `cluster_jobs/ui_cluster_run.py`
- `cluster_jobs/run_shard.sbatch`
- `cluster_jobs/combine_shards.py`
- `cluster_jobs/patch_ui.py`
- patched `roboaixrf/main.py`
- patched `python_code/roboai_xrf_frontend/components/run_page.py`
- patched `python_code/roboai_xrf_frontend/builder.py`

Historical five-shard run directories and logs are also present locally and show
successful runs on the shared `/srv/cluster/TEMPO_XRF_REPO` path.

On 2026-10-27, `origin/front` was fetched and had advanced to `ebabe36`. Its eight
new commits add only `final_fcking_setup_istg.sh`, `python_code/script.py`, and
`requirement.txt`; they do not overlap the saved cluster commit. The new installer
targets an online, full-machine rebuild under `$HOME`, defaults to branch
`new_geant4`, and includes a Geant4 null-secondary source patch. It must not be
blindly merged into the working NFS cluster installation. No upstream runtime or
cluster change needs to be ported for the queue work.

Direct comparison with management is **not yet verified**. The host was reachable,
but both laptop SSH keys were rejected for `mnode`; non-interactive SSH ended with
`Permission denied`. Do not claim the checkout is byte-identical to the active
management repository or virtualenv until the comparison in the deployment
section has been run with working credentials.

Management startup on 2026-10-02 confirmed that its shared frontend source is
initially the older implementation: the Build & run page displayed the fixed
"Distribute this run across five nodes" control. After selective deployment, the
new Single node/Distributed controls and configurable node selector appeared.
However, live discovery reported that `sinfo -h -N -p debug -o %N` exceeded its
five-second timeout, so the UI showed the documented fallback inventory. Slurm
controller/configuration health must be diagnosed before treating a UI-started
run as valid.

Initial Slurm diagnostics on management found `/etc/slurm/slurm.conf` present,
both `munge` and `slurmctld` active, and TCP port 6817 listening on all addresses.
`scontrol ping` immediately reported the primary controller UP, but both ordinary
and `SLURM_CONF_SERVER=192.168.10.3:6817` `sinfo` queries timed out after 15
seconds with status 124. This rules out missing configuration, a stopped or
unreachable controller, and merely increasing the frontend's five-second timeout.
All Slurm client and controller packages are version 26.05.4. `squeue`,
`scontrol show partition`, `scontrol show nodes`, and `scontrol show config` also
timed out, while the controller remained almost idle and still accepted batch
submissions. This isolates the fault to a wedged state-reading RPC path rather
than version skew or total controller failure. UI submissions 147 and 148 were
allocated to `node-01-001` but exited 127. Their task logs proved that
`run_cluster.sbatch` derived `/var/spool/slurmd` as the repository from Slurm's
spooled script copy, then could not find `cluster_jobs/run_shard.sbatch`. The
controller now receives the shared repository as an explicit argument, covered by
a regression test that executes it from a simulated spool path. The fix was
deployed and all 14 tests passed on management. Address-order checks subsequently
showed IPv4 `192.168.10.3` first, and controller log/state directory permissions
were correct. A live `SIGPROF` capture taken while `sinfo` was hung showed
`requests:0`, no queued controller work, and only the listening socket; `ss` also
showed no connection at that instant. A subsequent syscall trace supplied the
missing evidence: `sinfo` connected to `192.168.10.3:6817`, authenticated through
`/run/munge/munge.socket.2`, sent its request, and received the controller's
partition reply immediately. It then stalled in a DNS poll while resolving
`mnode-01.ad.local` through `193.166.149.122`; the outer 12-second timeout killed
the client. An ordinary `sinfo` immediately after the trace succeeded and listed
all eight nodes idle with 80 CPUs and 191544 MiB each. The repository, NFS,
Munge, controller RPC, and node inventory are therefore functioning; the
observed discovery failure is an intermittent/local hostname-resolution problem.
Confirm `/etc/hosts`, the `hosts:` NSS order, `/etc/resolv.conf`, and repeated
query latency before a real cluster smoke test.

Follow-up checks confirmed that management had no `mnode-01` or
`192.168.10.3` entry in `/etc/hosts`. Its NSS order was
`files dns myhostname`, while NetworkManager configured the `ad.local` search
domain and DNS servers `193.166.149.122` and `193.166.149.115`. Five consecutive
eight-second `sinfo` checks all timed out. This matches the trace: lookup falls
through the empty hosts file to external DNS and stalls on
`mnode-01.ad.local` before the later `myhostname` fallback. The entry
`192.168.10.3 mnode-01 mnode-01.ad.local` was added to `/etc/hosts`, after
backing it up as `/etc/hosts.before-tempo-slurm-20261002`. `getent` then resolved
the short name directly to `192.168.10.3`, and five consecutive `sinfo` checks
all returned the eight idle nodes in 0.00--0.01 seconds. Hostname resolution is
repaired; proceed to the real cluster smoke test. This was not a Slurm, NFS, or
repository deployment failure.

The first real eight-node smoke test was Slurm job 150, using 40 workers and 100
events per node. All eight distinct nodes were allocated concurrently with
40 CPUs per task; observed binding on the failed node logs was CPUs `0-39` with
mask `0xffffffffff`. Five shards completed, while shards 5--7 on
`node-02-002`, `node-02-003`, and `node-02-004` exited 127 because the shared
simulation executable could not load `libxerces-c-3.2.so`. The controller
correctly rejected the incomplete run, retained the five-shard merge only as an
unpublished artifact (500 simulated events, 34 `MyTree` rows), and reported all
three failures. Diagnose package/loader-path consistency across the nodes before
repeating the smoke test; do not treat this partial artifact as a result.

A one-task-per-node loader probe confirmed the cause. `node-01-001` through
`node-01-004` and `node-02-001` have `xerces-c-3.2.5-1.el9.x86_64`, and `ldd`
resolves `libxerces-c-3.2.so` from `/usr/lib64`. `node-02-002`, `node-02-003`,
and `node-02-004` report that `xerces-c` is not installed and `ldd` reports the
library as not found. All eight tasks showed the same `LD_LIBRARY_PATH`, ruling
out a per-node Geant4 environment difference. Install the `xerces-c` runtime
package (the `-devel` package is not needed to execute the already-built binary)
on those three nodes, verify with `ldd`, and rerun the full smoke test.
An initial `dnf install xerces-c` on `node-02-002` returned no package because
only Rocky BaseOS, AppStream, and Extras were enabled. The installed
`xerces-c-3.2.5-1.el9` build on the working nodes is an EPEL 9 package. Enable
`epel-release` on each of the three missing nodes before installing `xerces-c`.
On `node-02-003`, the external `eno2` connection could not obtain a DHCP lease;
the private cluster `eno1` interface remained healthy at `192.168.10.10`.
Therefore, stage the signed EPEL release and Xerces RPMs once from management
under the shared `/srv/cluster` tree and install the local RPMs with repositories
disabled on the three nodes. This avoids making compute-node Internet access a
runtime or provisioning requirement. Diagnose the `eno2` DHCP failure separately
if external connectivity is required later.
`node-02-002`, `node-02-003`, and `node-02-004` subsequently enabled
`epel-release-9-10.el9` and successfully installed `xerces-c-3.2.5-1.el9`.
Their loaders now resolve Xerces from `/lib64/libxerces-c-3.2.so`. Manual `ldd`
checks also reported Geant4 libraries as missing only because those checks did
not first source the shared `geant4.sh`; the production shard does source it.
The three-node Xerces dependency inconsistency is repaired. Repeat the complete
eight-node smoke test to close the original reproduction loop.

The repeated full smoke test, Slurm job 154, passed on 2026-10-02. It selected
all eight documented nodes, allocated one 40-worker shard to each, completed all
800 requested events (100 per node), and merged them into
`cluster_runs/20261002_161157_c47e02be_cluster-smoke/combined_response.root`.
The merged ROOT file reported 800 simulated events and 49 `MyTree` rows. The
smoke tool verified eight distinct successful nodes and printed `PASS`; this
closes the original eight-node execution and Xerces failure reproduction loop.

## Outstanding uncertainties

- The active `roboaixrf` module may resolve inside the management virtualenv and
  may contain edits not present in this checkout. Inspect `roboaixrf.__file__`
  and diff it before deployment; do not overwrite an unverified virtualenv copy.
- The management checkout was reported as being restored after an accidental
  replacement, but its final commit/file parity with this laptop branch has not
  been re-verified.
- A 2026-10-27 comparison between the live production checkout and the clean
  queue-test checkout found substantial overlap: `roboaixrf/main.py` produced a
  927-line diff and the frontend `run_page.py` a 229-line diff. Production has
  detector-noise, simulation-time, seed, and progress changes that are unrelated
  to the queue and must be preserved. All eight compared `cluster_jobs` runtime
  files also differ, including `combine_shards.py`. Do not copy these files over
  production wholesale; review the complete cluster diff and port only the
  dynamic-queue changes into the restored production implementation.
- The exact production versions of `roboaixrf/main.py`, frontend `run_page.py`,
  and `combine_shards.py` were retrieved into `management_snapshot_20261027` on
  the laptop. A separate `management_candidate_20261027` preserves the production
  controller/UI behavior, adds only the queue argument, selector, preview, and
  launcher flags, and uses the seven queue runtime files. Production's
  `combine_shards.py` is retained byte-for-byte, including its explicit uproot
  multithreaded file handler. The candidate passed all 17 cluster tests, Python
  compilation, both batch-script syntax checks, and the integration verifier.
  It was then used for the guarded selective production transfer.
- The guarded transfer to `/srv/cluster/TEMPO_XRF_REPO` completed with backups
  under `.deployment_backups/before_dynamic_queue_job597`. Initial production
  validation passed the 15 queue/runtime tests, the integration verifier, both
  batch syntax checks, and the offline launcher preflight. Two ancillary tests
  failed: production still had an older `deploy_to_mnode.sh` that omitted
  `tests/__init__.py`, and the restored launcher invokes the selected Python three
  times during preflight while the test required exactly one invocation. Every
  recorded invocation was the repository venv (`repo`), so no stale home venv was
  selected. The regression assertion now accepts one or more invocations only if
  all use the repository venv, and the current deployment helper includes the
  package marker. Both the laptop and merged-candidate suites then passed all 17
  tests. After deploying those two corrected files, the production suite also
  passed all 17 tests.
- The Slurm job-array queue passed live management smoke tests from both the
  clean side-by-side checkout and the selectively merged production checkout.
  Restarting the production UI and submitting one small UI-driven queue run are
  the remaining operational checks.
- Production Slurm job 805 completed one billion events using all 20 nodes,
  **70** workers per node, four chunks per node, 80 total chunks, and concurrency
  20. Every node processed exactly four chunks and 50 million events; faster
  nodes did not take a fifth chunk. Per-chunk time was 45.970--49.659 seconds
  (median 47.523), with median effective per-node throughput 263,029.97 events/s.
  Summed node time was 3,804.717 seconds, or 262,831.62 events/s per node. Node
  four-chunk totals were 186.889--195.948 seconds with only 1.15% coefficient of
  variation. This cluster was too uniform for four-chunk dynamic redistribution
  to help this run; repeated initialization and merging are now the leading
  explanation for the small regression. The UI/tqdm rate of 5,477,872.86
  events/s was a smoothed progress rate, not final wall throughput: even before
  queue and merge overhead, the slowest node bounds aggregate completion at
  about 5,103,395 events/s. This motivated a controlled production-scale matrix
  instead of using the progress-rate peak as the result.
- The production matrix subsequently completed with 500 million events per run
  on the same 20 nodes. It measured 70 and 80 workers with 1, 2, and 4 chunks per
  node. **80 workers with one chunk per node won at 5,119,920.84 events/s end to
  end.** At 80 workers, two chunks reached 4,707,859.15 events/s and four reached
  4,348,161.68; one chunk was therefore 8.75% faster than two and 17.75% faster
  than four. At one chunk, 80 workers was 9.22% faster than 70. Relative to the
  old 70-worker/four-chunk setting measured in the same matrix, the winning
  combination increased throughput by 27.80%. The production recommendation is
  now 80 workers and one chunk per selected node for this configuration and node
  set. The retained benchmark JSON is
  `benchmarks/20261027_140740_chunks.json`; Automatic mode consumes it.
- The first Automatic implementation used the short 100,000-event 40/80 worker
  benchmark as an absolute production throughput calibration. That benchmark
  was startup-dominated and would have capped a one-billion-event run at 32
  chunks per node (640 chunks on 20 nodes), repeating too much Geant4/ROOT/NFS
  overhead. That calibration must not be deployed. The corrected implementation
  learns only from matching completed runs whose median chunk lasts at least 15
  seconds, targets about 60 seconds per chunk, and caps Automatic at eight chunks
  per node. Manual still permits 1--32 for controlled benchmarks.
- Management's original Python environment is no longer available at its
  reported path. The current `/home/mnode/TEMPO_XRF_REPO/.venv` is an incomplete
  root-owned copy of the laptop Python 3.14 venv: it contains `pip3.14` but no
  `bin/python`. Management's default `python3` is 3.9.25 and has no Streamlit.
  Python 3.11.13 is installed at `/usr/bin/python3.11`; a clean venv was created
  at `/srv/cluster/TEMPO_XRF_REPO/.venv` while management temporarily had Internet
  access. `uproot>=5` was added to management's stale frontend requirements and
  installed as uproot 5.7.6. The complete import check for Streamlit, NumPy,
  pandas, Plotly, Pydantic, SpekPy, uproot, Awkward, xraylib, Matplotlib, h5py,
  and tqdm passed on management. Running the checked-in launcher from
  `/srv/cluster/TEMPO_XRF_REPO` also passed its complete offline preflight using
  the shared Geant4 setup and this venv.

The first post-queue validation attempt on management could run the integration
verifier but `python -m unittest -v tests.test_cluster_jobs` imported a different
top-level `tests` package from the virtualenv and reported that the repository
test module did not exist. The repository's `tests/` directory had no
`__init__.py`, so it was only a namespace-package candidate and could be shadowed
by a regular installed package. `tests/__init__.py` is now source controlled and
included in selective deployment. Until that one file is deployed, run the suite
directly with `PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO python
tests/test_cluster_jobs.py -v`.

## Implemented cluster behavior

- The UI discovers expanded node names from the `debug` partition with `sinfo`.
  `TEMPO_XRF_CLUSTER_NODES` can override the inventory. The documented eight
  nodes are only a fallback, so future Slurm nodes appear without code changes.
  Discovery is cached for 30 seconds and currently returns names regardless of
  whether a node is `IDLE`, `DOWN`, or `DRAIN`. Visibility therefore does not
  prove readiness. Qualify each new node's Slurm state, NFS mount, Geant4
  dependencies, CPU topology, and memory with a targeted smoke test before
  selecting it for production.
- Single-node and distributed modes both use the same validated controller path.
- A distributed run creates `selected_nodes * chunks_per_node` chunks, limited by
  the event count. Automatic mode scans this compiled run's history for up to
  three recent complete runs with the same `config.json` and worker count. It
  accepts them only when every chunk has a valid marker and the median chunk is
  at least 15 seconds, then calculates event-weighted per-node throughput. Until
  a matching long run exists, it uses a conservative production-scale fallback
  of 217,000 events/s at 40 workers and 274,000 at 80. It targets approximately
  60 seconds per chunk and returns 1--8 chunks per selected node. Manual mode can
  override that value from 1--32. Slurm receives a one-node job array with
  `%selected_nodes` throttling, so at most one full-node chunk runs per selected
  node at once and newly free nodes take pending chunks. Single-node UI runs use
  one chunk by default.
- A `benchmarks/*_chunks.json` result with the same `config.json` hash, exact
  selected-node set, worker count, and event total within a factor of two
  overrides the duration heuristic with its measured queue winner. Changing the
  configuration, nodes, workers, or workload scale safely falls back to learned
  representative timing or the conservative default.
- Queue calculations use the saved Beam-on events value. The UI names and formats
  that total. The confusing preview of 80 chunks at 1,250 events came from the
  previously saved 100,000-event value; 10,000,000 events with that same explicit
  queue shape would have produced 125,000-event chunks. On 2026-10-27 the verbose
  recommendation, inventory, queue-preview, timing, and save-reminder captions
  were removed from the run page to keep the production UI compact. Automatic
  sizing and measured benchmark selection are unchanged; their operational
  explanation remains in this document and `CLUSTER_IMPLEMENTATION.md`.
- For `N` chunks, chunk `i` receives
  `total // N + (i < total % N)` events. No zero-event shards are created.
- Each shard receives a unique adjacent seed pair derived from a recorded seed
  base. Benchmark pairs reuse the same seed base for 40 and 80 workers.
- Every node requests `--mem=185000`. Up to 40 workers uses
  `--hint=nomultithread`; 41–80 uses `--hint=multithread`; the requested Geant4
  workers and Slurm `--cpus-per-task` are identical. The `srun` step applies
  `--cpu-bind=verbose,threads`, and each marker records its observed Linux CPU
  affinity.
- Repeated node names in successful markers are expected. `run_manifest.json`
  records `chunk_count`, `max_concurrent_chunks`, the execution node for every
  chunk, a `node_summary` containing per-node chunk/event/timing totals, the
  copied-config hash, Slurm queue/execution time, merge time, and complete
  controller wall time.
- Every chunk must validate before the merged result is published. A failed or
  missing chunk still permits a diagnostic merge of successful outputs inside
  the timestamped run directory, never publication as the UI result.
- `cluster_jobs/patch_ui.py` is now an idempotent integration verifier. It can no
  longer reapply the obsolete five-node/16-GiB patch.

The allocation choices follow SchedMD's documentation for
[`sbatch --hint`](https://slurm.schedmd.com/sbatch.html),
[`srun --cpus-per-task` and CPU binding](https://slurm.schedmd.com/srun.html), and
[multicore/multithread support](https://slurm.schedmd.com/mc_support.html).
Geant4's documented MT seeding assigns seeds to events independently of worker
count, which supports paired 40/80 comparisons with the same starting seed:
[Geant4 MT random-number seeding](https://geant4.web.cern.ch/documentation/pipelines/master/bftd_html/ForToolkitDeveloper/OOAnalysisDesign/Multithreading/mt.html#random-number-generation-seeding-in-mt).

## Local validation

Validated on the laptop on 2026-10-27:

```bash
python3 -m unittest -v tests.test_cluster_jobs
python3 -m compileall -q cluster_jobs roboaixrf/main.py \
  python_code/roboai_xrf_frontend/components/run_page.py tests
bash -n cluster_jobs/run_cluster.sbatch cluster_jobs/run_shard.sbatch
git diff --check
```

All 23 unit/integration tests passed. The tests cover eight-node fallback and
future-node override discovery, exact event division, adaptive-throughput chunk
recommendations and bounds, representative-history filtering, measured-winner
matching by configuration/nodes/workers, benchmark-list validation, independent
seeds, 40/80 CPU and memory flags, throttled job-array
submission, repeated-node queue completion, per-node accounting, success-marker
gating, an end-to-end shard macro rewrite with a fake simulator, and execution
of the controller from a simulated Slurm spool path.
This laptop has no Slurm client, so the real array allocation was validated on
management as recorded below.

After deploying commit `6abc0ae` to `/srv/cluster/TEMPO_XRF_REPO`, all 23 tests
also passed in the production management virtualenv on 2026-10-27. The job 805
artifact directory occupied 326 MiB, and `/srv/cluster` had 46 GiB free on its
70-GiB filesystem. The planned six-run, 500-million-event benchmark matrix is
therefore expected to require roughly 1 GiB and has adequate free space.

The current 17-test suite also passed under the Python 3.11 management venv from
the clean NFS-visible checkout `/srv/cluster/TEMPO_XRF_QUEUE_TEST`. Both batch
scripts passed `bash -n`, and `patch_ui.py` confirmed that cluster integration is
present.

## Verify management before deployment

The laptop's system SSH include has unsafe permissions, so use `-F /dev/null`.
Working credentials are still required. Retrieve to a temporary comparison
directory; do not copy management files over this working tree:

```bash
SNAPSHOT=$(mktemp -d /tmp/tempo-management.XXXXXX)
mkdir -p "$SNAPSHOT/cluster_jobs" "$SNAPSHOT/roboaixrf" \
  "$SNAPSHOT/python_code/roboai_xrf_frontend/components"
rsync -a -e 'ssh -F /dev/null' \
  mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/cluster_jobs/ \
  "$SNAPSHOT/cluster_jobs/"
rsync -a -e 'ssh -F /dev/null' \
  mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/roboaixrf/main.py \
  "$SNAPSHOT/roboaixrf/main.py"
rsync -a -e 'ssh -F /dev/null' \
  mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/python_code/roboai_xrf_frontend/components/run_page.py \
  "$SNAPSHOT/python_code/roboai_xrf_frontend/components/run_page.py"
rsync -a -e 'ssh -F /dev/null' \
  mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/python_code/roboai_xrf_frontend/builder.py \
  "$SNAPSHOT/python_code/roboai_xrf_frontend/builder.py"
diff -ru "$SNAPSHOT/cluster_jobs" cluster_jobs || true
diff -u "$SNAPSHOT/roboaixrf/main.py" roboaixrf/main.py || true
diff -u "$SNAPSHOT/python_code/roboai_xrf_frontend/components/run_page.py" \
  python_code/roboai_xrf_frontend/components/run_page.py || true
diff -u "$SNAPSHOT/python_code/roboai_xrf_frontend/builder.py" \
  python_code/roboai_xrf_frontend/builder.py || true
```

Inspect the package actually used by the management virtualenv before choosing
which `roboaixrf/main.py` to activate:

```bash
ssh -F /dev/null mnode@192.168.10.3 \
  'source /srv/cluster/TEMPO_XRF_REPO/.venv/bin/activate && cd /srv/cluster/TEMPO_XRF_REPO/python_code/roboai_xrf_frontend && python -c "import builder, roboaixrf; print(builder.__file__); print(roboaixrf.__file__)"'
```

If that path is in `site-packages`, retrieve and diff its sibling `main.py` too.
Merge any management-only edits into the repository version. Do not overwrite the
virtualenv copy blindly. The safer steady-state is to start the frontend with
`PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO` after reconciling those differences.

## Selective deployment

The preferred deployment command is the guarded helper below. It refuses to run
on `mnode-01`, transfers only the intended files, and backs up replaced management
files under `.deployment_backups/before_dynamic_cluster`:

```bash
cd /home/nutty/Documents/TEMPO_XRF_REPO
./deploy_to_mnode.sh --dry-run
./deploy_to_mnode.sh
```

Preview exactly these files from the laptop repository root:

```bash
rsync -av --itemize-changes --dry-run --relative -e 'ssh -F /dev/null' \
  ./AGENTS.md ./docs/CLUSTER_CONTEXT.md \
  ./cluster_jobs/*.py ./cluster_jobs/*.sbatch \
  ./start_tempo_xrf.sh \
  ./roboaixrf/main.py \
  ./python_code/roboai_xrf_frontend/components/run_page.py \
  ./python_code/roboai_xrf_frontend/requirements.txt \
  ./tests/__init__.py \
  ./tests/test_cluster_jobs.py \
  mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/
```

After reviewing the itemized diff, repeat without `--dry-run`. This intentionally
does not deploy `python_code/roboai_xrf_frontend/builder.py`: it had pre-existing
laptop edits and the active management/package version is unverified.

Validate on management without submitting work:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source /srv/cluster/TEMPO_XRF_REPO/.venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}
python -c 'import roboaixrf; print(roboaixrf.__file__)'
python -c 'import numpy, uproot; print(numpy.__version__, uproot.__version__)'
python -m unittest -v tests.test_cluster_jobs
python -m compileall -q cluster_jobs roboaixrf/main.py \
  python_code/roboai_xrf_frontend/components/run_page.py tests
bash -n cluster_jobs/run_cluster.sbatch cluster_jobs/run_shard.sbatch
python cluster_jobs/patch_ui.py .
test -r /srv/cluster/software/geant4-11.4.2/bin/geant4.sh
sinfo -h -N -p debug -o '%N %T %c %m'
```

## Offline frontend launcher

Management has no Internet access. `start_tempo_xrf.sh` is an offline-only
launcher: it never runs `git`, a package manager, or a download command. It
prefers the shared Geant4 installation at
`/srv/cluster/software/geant4-11.4.2/bin/geant4.sh`, uses the existing management
virtualenv at `/srv/cluster/TEMPO_XRF_REPO/.venv` when present, and starts the
frontend on `0.0.0.0:8502` by default. It checks all required imports before
starting and reports a missing dependency without trying to install it.

Management verification on 2026-10-02 found the shared source intact at
`/srv/cluster/TEMPO_XRF_REPO`, including the frontend `main.py`. A failed
recursive `scp` created a separate, root-owned, incomplete source and venv under
`/home/mnode/TEMPO_XRF_REPO`. Do not use or extend that copied venv, and do not
copy a virtualenv between machines. Rebuild the management environment offline
in a user-owned location after confirming the available Python ABI.

After selectively transferring the script over the local network, start it from
the shared repository:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
./start_tempo_xrf.sh
```

An optional first argument changes the port, for example
`./start_tempo_xrf.sh 8501`. The paths and listen address can be overridden with
`TEMPO_XRF_REPO_DIR`, `TEMPO_XRF_VENV`, `TEMPO_XRF_GEANT4_SETUP`, and
`TEMPO_XRF_ADDRESS`. If a convenient home-directory command is wanted, create a
symlink once; the launcher resolves it back to the repository:

```bash
ln -s /srv/cluster/TEMPO_XRF_REPO/start_tempo_xrf.sh ~/start_tempo_xrf.sh
~/start_tempo_xrf.sh
```

Before restarting the frontend, an offline preflight can validate Geant4, the
virtualenv, and the required Python imports without opening a server:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
./start_tempo_xrf.sh --check
```

Restart Streamlit only after `squeue -u "$USER" -n tempo-xrf` shows no run that
must be preserved. The service/unit name has not been verified. If the frontend
is run manually, stop that process cleanly and start it with the repository first
on `PYTHONPATH`:

```bash
cd /srv/cluster/TEMPO_XRF_REPO/python_code/roboai_xrf_frontend
source /srv/cluster/TEMPO_XRF_REPO/.venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}
exec python -m streamlit run main.py
```

If it is managed by systemd, first identify the existing unit with
`systemctl --user --type=service | rg -i 'streamlit|tempo|xrf'`, add the same
`PYTHONPATH` to that unit's environment, then restart that existing unit. Do not
invent a new unit or overwrite the virtualenv package.

## Dynamic-queue smoke test

Use a frontend run directory that already contains compiled `config.json` and
`run.mac`. The smoke test discovers all current `debug` nodes, creates two queued
chunks per selected node, runs 100 total events per selected node with 40 workers,
refuses partial publication, verifies the complete event count, and prints how
many chunks each eligible node actually processed:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source /srv/cluster/TEMPO_XRF_REPO/.venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}
python cluster_jobs/cluster_smoke_test.py \
  python_code/roboai_xrf_frontend/runs/full_xrf_example \
  --events-per-node 100 --chunks-per-node 2 --workers 40
```

The command prints the artifact directory and `node_summary`. Inspect
`run_manifest.json`, `combined_response.json`, and each
`logs/slurm-<array>_<chunk>.log`; the first chunk line records node, event count,
worker count, allocated CPUs, affinity, and seeds.

The first live dynamic-queue smoke test passed on management on 2026-10-27 as
Slurm job 589. It ran commit `550f820` from the clean side-by-side checkout
`/srv/cluster/TEMPO_XRF_QUEUE_TEST`, using `node-01-001` through
`node-01-004`, 40 workers, two chunks per node, and 100 total events per selected
node. Slurm completed all eight queued chunks with a maximum concurrency of four.
Each node processed two chunks and 100 events; all 400 requested events validated
and merged successfully. The artifacts are under
`cluster_runs/20261027_125541_62cba83c_cluster-smoke` in that checkout's
`full_xrf_example` run directory. This validates array scheduling, repeated-node
work pickup, shared-NFS markers, complete-result gating, and merging. It does not
yet replace the dirty production checkout or prove the best production chunk
duration.

A subsequent all-node qualification passed as Slurm job 597. It discovered and
selected all 20 registered nodes from `node-01-001` through `node-05-004`, queued
40 chunks with maximum concurrency 20, and completed two 50-event chunks on every
node. All 2,000 requested events validated and merged; the combined ROOT file had
119 `MyTree` rows. Its artifacts are under
`cluster_runs/20261027_125803_da9009d6_cluster-smoke` in the clean checkout's
`full_xrf_example` run directory. This verifies the NFS path, executable runtime
dependencies, 40-CPU allocations, result markers, and queue execution on all 20
nodes.

After the selective merge into `/srv/cluster/TEMPO_XRF_REPO`, the production
path passed its smoke test as Slurm job 637. It used `node-01-001` through
`node-01-004`, queued eight chunks with concurrency four, completed two 50-event
chunks on every node, and validated and merged all 400 requested events. The
preserved production `combine_shards.py` completed successfully and reported
five `MyTree` rows. Artifacts are under
`cluster_runs/20261027_131259_55dae82c_cluster-smoke` in the production
`full_xrf_example` run directory. This closes the production-path deployment and
merger compatibility check; only a frontend restart and UI-submitted run remain.

## Repeatable 40-versus-80 benchmark

Run both modes on the same exclusive node, with identical paired seeds and event
counts. Three repetitions alternate the order to reduce warm-cache and thermal
bias. The measured interval includes Geant4 initialization, event transport, and
ROOT writing, but excludes Slurm queue time and the later cross-shard merge:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source /srv/cluster/TEMPO_XRF_REPO/.venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}
python cluster_jobs/benchmark_workers.py \
  python_code/roboai_xrf_frontend/runs/full_xrf_example \
  --node node-01-001 --events 100000 --repetitions 3 --seed-base 424242
```

Choose an event count that makes each timed run long enough to dominate startup
cost (at least a few minutes is preferable). The script reports median events/s,
the 80/40 throughput ratio, and the measured winner, and saves the full JSON under
the run's `benchmarks/` directory. Do not select 80 merely because more logical
CPUs are available; set the production worker count to the measured winner.

## Measurement status

A valid paired benchmark completed on `node-01-001` on 2026-10-02 using 100000
events per run, three repetitions per worker count, alternating execution order,
and paired seed bases beginning at 424242. Jobs 155--160 all completed and
produced matching paired event-row counts. Results:

- 40 workers: median **22568.57 events/s**
- 80 workers: median **28557.48 events/s**
- 80/40 throughput ratio: **1.265x**
- measured recommendation: **80 workers per node**

The full measurements are stored at
`python_code/roboai_xrf_frontend/runs/full_xrf_example/benchmarks/20261002_161346_workers.json`.
Use 80 workers for maximum measured throughput on this hardware; retain 40 as the
physical-core-only option. Each 100000-event run lasted only a few seconds, so a
larger-event confirmation is advisable if long-production-run performance must
be characterised independently of initialization and ROOT-output overhead.

## Repeatable queue-depth benchmark

`cluster_jobs/benchmark_chunks.py` compares a matrix of worker counts and chunk
counts on the same compiled configuration, nodes, event count, and paired seed
base. It measures end-to-end controller time, including Slurm waiting,
Geant4, validation, and merging, because that is the throughput visible to the
user. With two repetitions it reverses the order in the second pass to reduce
temperature, cache, or cluster-drift bias. It never publishes over the current
top-level result.

For the production workload, first compare the observed 70-worker setting with
80 workers and 1/2/4 chunks using 500 million events. This keeps every tested
chunk representative while reducing the initial six-run matrix cost:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source .venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO
python cluster_jobs/benchmark_chunks.py \
  python_code/roboai_xrf_frontend/runs/full_xrf_example \
  --events 500000000 --workers 70,80 --chunks 1,2,4 --repetitions 1
```

Use `--nodes` to reproduce an exact UI selection. The script writes every job ID,
artifact path, node distribution, Geant4 node-seconds, end-to-end rate, medians,
the winner for each worker count, and the overall winning combination under
`<config_dir>/benchmarks/*_chunks.json`. Automatic mode consumes the per-worker
winner only when configuration, selected-node set, and event scale match. Run a second
alternating repetition only if the first-place margin is small or results are
noisy. Check NFS free space first because every non-published benchmark still
retains its shard and combined ROOT artifacts.

Job 805 confirmed representative 47.5-second chunks and about 262,832 events/s
per node at 70 workers. Its node totals varied by only 1.15%, and all nodes ran
exactly four chunks, so extra queue depth did not rebalance work. This evidence
led to the production-scale worker/chunk matrix below.

That comparison is now complete. Results in end-to-end events/s were:

| Workers | 1 chunk/node | 2 chunks/node | 4 chunks/node |
|---:|---:|---:|---:|
| 70 | 4,687,623.83 | 4,493,892.23 | 4,006,266.53 |
| 80 | **5,119,920.84** | 4,707,859.15 | 4,348,161.68 |

Use **80 workers and one chunk per selected node** for this full-XRF workload on
the current 20-node set. Retain additional chunks as a manual option for a future
heterogeneous cluster, transiently unreliable nodes, or a materially different
configuration whose own benchmark demonstrates a benefit.
