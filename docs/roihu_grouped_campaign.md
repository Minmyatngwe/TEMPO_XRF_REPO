# Submit all prepared cases through a smaller array

## Resume the current scratch campaign in grouped allocations (22 November)

The user supplied a snapshot of 1,428/7,919 completed cases, 1,277 precision
passes, five rejections and 6,486 unfinished cases. Slurm showed two running
`xrf-screen-*` jobs and 98 waiting for priority. Later accounting showed successful
recent cases waiting roughly 4--13 hours before execution, often running for
only 8--28 minutes (some ran much longer). These are user-supplied snapshots,
not direct remote queries or an audit of all campaign results. They establish
long recent queue waits, not a measured full-campaign speedup from any change.

The existing `roihu_grouped_campaign.sbatch` can resume the **current** campaign.
Each of its 200 array tasks keeps a 32-CPU/32-GiB allocation while processing
its 39--40 assigned rows. With the previous foreground controller, every case
requested a fresh allocation. Grouping reduces repeated scheduling between
cases; initial queue delays, account limits and cluster demand still apply.
The suggested `%100` cap preserves the previous maximum requested concurrency.
The 72-hour limit applies to each task's entire sequence, not each case.

Use the existing frozen campaign, whose project-side path links to scratch:

```text
/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params
  -> /scratch/project_2020793/roihu_results_8k_params
```

No new preparation, binary rebuild, source replacement or CSV generation is
needed. The launcher is outside the frozen worker's implementation hashes. The
unchanged worker accepts the controller's additional plan metadata, verifies
completed HDF5s before skipping them and reuses validated ROOT batches. Previously
rejected rows may repeat their one-primary preflight. Unfinished batches without
validated markers are rerun. Physics, seeds, event budgets and precision policy
remain those of the frozen plan.

### Transfer, stop the old controller, then submit once

On management the ready archive is
`roihu-transfer-hwXvdL/roihu_grouped_resume_20261122.tar.gz`.
Download it using the management file explorer and upload it into
`/projappl/project_2020793/tempo_xrf` using the Roihu file explorer. On Roihu:

```bash
cd /projappl/project_2020793/tempo_xrf
tar -xzf roihu_grouped_resume_20261122.tar.gz --keep-old-files
cd roihu_grouped_resume_20261122
sha256sum --check SHA256SUMS
```

Leave the current controller running until the transfer and checksum check
succeed. Then press **Ctrl+C in the controller's tmux window** (not the
read-only progress viewer), wait for it to return to the prompt and inspect:

```bash
squeue -u "$USER" -o '%.18i %.32j %.12T'
```

Wait until all old `xrf-screen-*` jobs have left the queue. This cancels current
incomplete batches; completed cases and validated batches are retained. Do not
run both launchers against the same campaign. The grouped launcher uses per-case
worker locks but does not hold the foreground controller's campaign lock. If
old jobs remain after a controller failure, inspect their exact IDs before
cancelling them; do not cancel unrelated work.

From the extracted directory, the following guarded block refuses to submit
while any old XRF jobs or a previous grouped submission remain visible. Do not
restart the old controller after this check. It runs a scheduling check first
and submits only if that succeeds:

```bash
(
set -euo pipefail
campaign_dir=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params
active_xrf=$(squeue -h -u "$USER" -o '%j' | awk '/^xrf-(screen-|all-cases)/ {print}')
if [ -n "$active_xrf" ]; then
    echo "XRF jobs still queued/running; stop the old controller and wait before switching."
    exit 1
fi
sbatch --test-only --array=0-199%100 \
  --output="$campaign_dir/logs/grouped_%A_%a.log" \
  roihu_grouped_campaign.sbatch "$campaign_dir"
sbatch --array=0-199%100 \
  --output="$campaign_dir/logs/grouped_%A_%a.log" \
  roihu_grouped_campaign.sbatch "$campaign_dir"
)
```

This requests 200 tasks with at most 100 running, subject to available resources
and the account's actual limits. A successful scheduling check is not a guaranteed
start time. Record the actual submitted array ID; do not submit the full array
again while it is active. Jobs run independently of tmux after submission. Use
the existing read-only progress viewer against the same campaign path. Old
`screen_row_*.log` files no longer describe current grouped jobs; inspect
`logs/grouped_ARRAYID_TASKID.log`, native batch logs and `squeue` instead. Summary
CSV/JSON files are not refreshed per case; the progress viewer reads case records.

After the array has ended, inspect failed/timed-out task IDs and retry only those
indices, for example `--array=5,17%100` with the same launcher and campaign path.
Always retain the launcher's stride of 200, even on a subset retry. A task failure
does not imply that its earlier cases failed; their verified outputs are skipped
on retry. Reusing a full 72-hour allocation for all remaining assigned cases is
not guaranteed to finish every task. Check current scratch quota as more outputs
accumulate; this switch does not alter storage use or remove saved data.

Offline checks cover exact-once full-array coverage, retry mapping, failure and
signal handling, original worker resume and controller behaviour. A further
synthetic ROOT/HDF5 test verifies reuse of a foreground-controller plan through
a project-side symlink, saved-batch reuse, skipping completed results and refusal
of changed physics hashes. No live Roihu submission or throughput measurement
has been performed from management.

## Earlier generation and campaign history (16--17 November)

The user reported successful 45,000-candidate parameter generation on Roihu as
job 3136346: 7,919 accepted new configurations after exclusions, with no exact
matches to the local-assignment snapshot. The generation log ended at 1,205
seconds, approximately 20 minutes. These were generated parameters, not
completed Geant4 cases.

The prepared campaign was subsequently validated here:

```text
/scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_3136346/simulation_campaign_be3a96798b8b
```

Its full `0-7918%7919` array failed Slurm's scheduling check with `Invalid job
array specification`. That message did not establish the exact configured array
limit, and no simulation submission followed the failed check. An earlier
`simulation_campaign_all` directory had no `plan.json` and was incomplete; it
was left intact. The valid campaign above should be reused.

## Launcher

`cluster_jobs/roihu_grouped_campaign.sbatch` assigns every case to one of 200
array tasks, indexed 0–199. Task k processes rows k, k+200, k+400 and so on until
the saved case count is reached. For 7,919 cases, 119 tasks have 40 cases each
and 81 have 39. Each task uses 32 CPUs and 32 GiB, processing one case at a time;
Slurm determines how many of the 200 tasks run concurrently.

All 7,919 cases are assigned in this single submission. There is no manual
wave-release loop and no inner `sbatch` call. This packaging uses a smaller array
specification; it does not bypass scheduler resource or account policies.

The launcher is separate from the frozen campaign code. It validates the existing
plan in its allocated environment, then invokes the existing worker with an
explicit `--row-index`. It changes neither inputs, seeds, physics, stopping rules,
the Python environment nor the simulator binary. Existing per-case directories,
success markers, hash checks, HDF5 publication and batch-resume behaviour remain
those of `roihu_campaign.py`.

## Run on Roihu

Download the new `.sbatch` file from management and upload it to the current
Roihu working directory, for example
`/scratch/project_2020793/tempo_xrf/parallel_generation_20261116`.
No installation or replacement of hashed source is needed.

```bash
campaign_dir=/scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_3136346/simulation_campaign_be3a96798b8b
sbatch --test-only --output="$campaign_dir/logs/all_%A_%a.log" roihu_grouped_campaign.sbatch "$campaign_dir"
```

If the scheduling check succeeds, submit once:

```bash
sbatch --output="$campaign_dir/logs/all_%A_%a.log" roihu_grouped_campaign.sbatch "$campaign_dir"
```

The output names record both the array job ID and its task index. Each log also
prints the campaign row being processed. Case-specific outputs remain below the
saved campaign's `cases/` and `results/` directories. Use the existing campaign
`report` command for case-level completion and precision summaries.

## Failures and resuming

The time limit is 72 hours **per array task**, covering its sequence of cases.
Finishing all assigned cases within that allocation is not guaranteed. A timed
out or failed task can be resubmitted without changing the saved campaign. For
example, to retry tasks 5 and 17:

```bash
sbatch --array=5,17 --output="$campaign_dir/logs/all_%A_%a.log" roihu_grouped_campaign.sbatch "$campaign_dir"
```

The stride remains 200 even for subset retries. The worker verifies and skips
completed cases, and checks saved production batches before reusing them.
Unclassified case errors are logged, later assigned cases are attempted and the
array task ultimately exits nonzero. Signal exits stop the task. Recognized
configuration rejection and precision-cap outcomes retain the existing worker's
meaning and must be read from case records, not inferred from shell exit alone.

## Verification

Four offline tests exercised the actual shell script from a simulated Slurm
spool path, with a fake environment/worker and no scheduler or particle transport.
They verified exact-once coverage of all 7,919 indices across the 200 tasks,
single-task retry mapping, continued independent work after a case failure,
and stopping after a signal exit. Shell syntax validation passed. This launcher
was subsequently submitted by the user as array **3138711**, after a successful
scheduling check (3138682). The check estimated a start on 17 November at
13:25:58, with 32 processors per task. These are user-supplied scheduler outputs,
not direct assistant observations. A subsequent task-0 log showed
`START lane=0 row=0 total_cases=7919`, followed by two `DEBUG APERTURE` / `done`
pairs. Those messages originate in detector construction and configuration JSON
writing, consistent with the preflight and first production-batch setup. They
show that task 0 started; they do not establish transport or case completion.
The user later reported 2,275 case success markers on 17 November. That count
has not yet been checksum-audited by the assistant; see
`docs/roihu_result_inspection.md` for inspecting the saved results.
