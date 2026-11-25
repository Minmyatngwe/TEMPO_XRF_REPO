# One foreground script for concurrent Roihu cases

**Latest recovery report, 19 November:** the user confirmed `Storage switch
complete`, projappl usage reduced to 9.4G/15G, and scratch at 14G/250G. New
requests 3229030--3229040 were queued after resume. The original logical Campaign
path now links to `/scratch/project_2020793/roihu_results_8k_params`; keep that
active scratch target. The same controller and progress-viewer commands using
the original project-side path remain valid. Job starts after recovery have not
yet been reported. The following sections retain the failure/recovery procedure.

**19 November recovery status:** the actual `Campaign/roihu_results_8k_params`
run stopped when `/projappl` quota prevented row 283's partial HDF5 write.
Repeated resubmission cannot fix that storage failure. Keep completed HDF5 and
validated ROOT batches intact. The user supplied `csc-workspaces`: `/projappl`
17G/15G with 79K/150K files, scratch 0/250G with 0/500K files. The byte quota is
exceeded. The path/setup commands
below record the earlier workflow and are not a remedy for a full quota.
Suitable larger storage plus a link at the exact original Campaign path can
preserve the user's visible folder and saved absolute paths, or an adequate
quota increase can preserve physical placement. A synthetic path/checksum check
confirmed the existing worker can read its unchanged plan, saved batch paths and
completed markers through such a preserved-path link. The first recovery step
is a verified copy to scratch as described next. No remote migration or deletion
has yet been observed/performed. Space for the full future campaign has not
been established by the current quota report.

## Quota recovery: copy and verify before switching paths

Keep the simulation controller stopped and ensure no XRF jobs are queued/running.
The original data remains unchanged during this phase. On Roihu, copy all campaign
files (including the frozen plan, completed HDF5s and validated ROOT batches):

```bash
project_run=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params
scratch_run=/scratch/project_2020793/roihu_results_8k_params
mkdir -p "$scratch_run"
rsync -a --sparse --info=progress2 --stats -- "$project_run/" "$scratch_run/"
```

After the copy succeeds, run a checksum comparison. This is a **dry run**:

```bash
rsync -anc --delete --itemize-changes -- "$project_run/" "$scratch_run/"
```

No output and a zero exit status means no differences were found. Differences
or errors must be resolved before removing any original data. The planned next
phase retains the original logical Campaign path as a link to this verified
scratch directory, then frees the verified project-side duplicate. Because saved
absolute paths and the plan signature remain usable through the link, completed
cases and batches can be resumed rather than regenerated. A `.h5.partial` file
is not a completed case and is not promoted by copying it.

### Activate the verified copy and resume

The user reported the copy/verification done. With the controller still stopped,
the following guarded block rechecks the source and target, creates a temporary
link before renaming anything (so link-creation failure leaves the original in
place), switches the visible Campaign path, compares its plan against the old
copy, and only then removes the duplicate project-side data. Scratch data stays
at `/scratch/project_2020793/roihu_results_8k_params`.

```bash
(
set -e
project_run=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params
scratch_run=/scratch/project_2020793/roihu_results_8k_params
changes=$(rsync -anc --delete --itemize-changes -- "$project_run/" "$scratch_run/")
if [ -n "$changes" ]; then
    printf '%s\n' "$changes"
    echo "Copy differs; original folder retained."
    exit 1
fi
ln -s -- "$scratch_run" "$project_run.scratch_link"
mv -T -- "$project_run" "$project_run.projappl_copy"
mv -T -- "$project_run.scratch_link" "$project_run"
test "$(readlink -f -- "$project_run")" = "$(readlink -f -- "$scratch_run")"
cmp -- "$project_run.projappl_copy/plan.json" "$project_run/plan.json"
rm -rf -- "$project_run.projappl_copy"
echo "Storage switch complete."
csc-workspaces
)
```

Continue only after `Storage switch complete`. On a failure, retain both storage
copies and inspect the command output. After a switch succeeds, the visible
project-side Campaign folder is a symlink to the active scratch data; its target
must remain in place. Do not run the earlier whole-scratch cleanup instructions
against this active target. Check quota growth during the resumed campaign;
250G free before copying is not a proven whole-campaign storage budget.

Load the documented Roihu environment in the controller's tmux shell and resume:

```bash
python -u /projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117/roihu_screen_run.py \
  --campaign-dir /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params \
  --resume --concurrency 100
```

`Path.resolve()` makes new writes go to scratch. Old absolute project-side paths
in validated batch records and success markers still work through the link. The
plan, seeds, source/binary hashes and physics are not changed. The progress view
may show the resolved scratch path in its heading; the same files remain visible
under the original Campaign folder in the file browser.

The user requested stopping the previous campaign, adding the local 400 eV
sample-electron cut, and running several cases from one script in `screen`.
Roihu does not provide `screen`; use `tmux` for the persistent terminal session.
The user subsequently chose `TEMPO_XRF_REPO/Campaign/` for all new outputs and
explicitly authorized deleting the entire old
`/scratch/project_2020793/tempo_xrf` tree, including earlier campaigns.
These are instructions and a prepared transfer bundle; no remote cancellation,
file replacement, rebuild or simulation has been performed by the assistant.

`roihu_screen_run.py` is the single entry point. Run it on a Roihu login node
in `tmux`; it requests one `srun` compute allocation per case and keeps at
most `--concurrency` requests pending/running. Scheduler availability determines
how many actually run. Geant4 transport and case processing execute on compute
nodes. The terminal shows prefixed worker and native Geant4 logs, per-batch
photon counts/relative SE and case completion. Files remain in the campaign
directory, including `summary.json`, `summary.csv`, per-case logs and HDF5s.

The controller uses the existing `cluster_jobs/roihu_campaign.py` worker and
campaign factories. It retains 250M-primary batches, the 0.4% total-spectrum
relative-SE target and the Roihu worker's strict 3B cap. The old management
loop can overshoot that cap by one batch; this controller retains the existing
Roihu cap. Output remains one HDF5 per completed case. It does not regenerate
parameters, run detector noise or change management execution.

## 1. Stop the previous campaign on Roihu

The last user-reported production array was **3138711**. In the Roihu terminal:

```bash
scancel 3138711
squeue -j 3138711
squeue -u "$USER"
```

Cancellation stops both running and pending array elements. Saved files remain;
the current unfinished batch may need rerunning. Wait until this array has left
the queue before replacing/rebuilding its executable. Check the user queue for
any other XRF jobs using that executable too. An empty result or "Invalid job id"
for the finished/cancelled array means that ID is no longer in the active queue.

## 2. Transfer the prepared bundle

On management, download this file through VS Code Explorer to Windows:

```text
/srv/cluster/TEMPO_XRF_REPO/roihu-transfer-hwXvdL/roihu_screen_run_20261118_tmux.tar.gz
```

Upload it through the Roihu VS Code connection to:

```text
/projappl/project_2020793/tempo_xrf/
```

The archive contains the controller, the complete current local
`physicsList.cpp`, this guide and SHA-256 checksums. It contains no binaries,
virtual environments or production data. In the Roihu terminal:

```bash
cd /projappl/project_2020793/tempo_xrf
tar -xzf roihu_screen_run_20261118_tmux.tar.gz --keep-old-files
cd roihu_screen_run_20261117
sha256sum --check SHA256SUMS
```

Continue only if all three checks pass. Existing Roihu Python campaign modules
and `.venv_roihu` are reused; no packages need installing.

## 3. Copy the matching physics source and rebuild

After the old XRF jobs have stopped:

```bash
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
export TEMPO_XRF_GEANT4_SETUP=/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh
cp -pn "$TEMPO_XRF_REPO/geant4_code/src/physicsList.cpp" "$TEMPO_XRF_REPO/geant4_code/src/physicsList.cpp.before_400ev"
cp -pn "$TEMPO_XRF_REPO/geant4_code/build/sim" "$TEMPO_XRF_REPO/geant4_code/build/sim.before_400ev"
diff -u "$TEMPO_XRF_REPO/geant4_code/src/physicsList.cpp" physicsList.cpp
```

The expected change is the cut code described below. `diff` exits 1 when it
finds differences. If other substantive remote edits appear, reconcile those
before copying. Then copy the supplied local source into its source location:

```bash
cp physicsList.cpp "$TEMPO_XRF_REPO/geant4_code/src/physicsList.cpp"
module load cmake/3.31.11
source "$TEMPO_XRF_GEANT4_SETUP"
srun --account=project_2020793 --partition=small \
  --nodes=1 --ntasks=1 --cpus-per-task=8 --mem=16G --time=00:30:00 \
  cmake --build "$TEMPO_XRF_REPO/geant4_code/build" --parallel 8
```

Wait for a successful build ending in `Built target sim` before running the new
campaign. This rebuilds the XRF application. Keep the existing patched Geant4
installation, including its required directional-splitting fix.

The cut is implemented in **`geant4_code/src/physicsList.cpp`**, in three places.
The supplied full file already includes all three:

1. Header includes:

   ```cpp
   #include "G4Electron.hh"
   #include "G4ProcessManager.hh"
   #include "G4UserLimits.hh"
   #include "G4UserSpecialCuts.hh"
   #include <cfloat>
   ```

2. At the end of `PhysicsList::ConstructProcess()`, immediately after
   `G4VModularPhysicsList::ConstructProcess();`:

   ```cpp
   auto* electronProcesses = G4Electron::ElectronDefinition()->GetProcessManager();
   electronProcesses->AddDiscreteProcess(new G4UserSpecialCuts());
   ```

3. In `PhysicsList::SetCuts()`, immediately after
   `sampleRegion->SetProductionCuts(sampleCuts);`:

   ```cpp
   static G4UserLimits sampleElectronLimits(DBL_MAX, DBL_MAX, DBL_MAX, 400 * eV);
   sampleRegion->SetUserLimits(&sampleElectronLimits);
   ```

There is no JSON or macro setting to switch this hardcoded addition on. Both
process registration and region limits must be compiled into the executable.
The controller checks the source's 400 eV expression and the binary's special-cut
symbol before preparing a run. These are audit indicators; rebuilding the
supplied source is what establishes the intended implementation.

## 4. Run the new campaign in tmux

Start tmux on the **Roihu login node**, outside a Slurm allocation. The
user-reported extracted bundle is under `/projappl`, rather than `/scratch`:

```bash
cd /projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117
tmux new-session -s xrf-cuts
```

Inside tmux, load the existing Roihu environment:

```bash
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
export TEMPO_XRF_GEANT4_SETUP=/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh
module load python-data/3.12-14.10
source "$TEMPO_XRF_GEANT4_SETUP"
source "$TEMPO_XRF_REPO/.venv_roihu/bin/activate"
export PYTHONPATH="$TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}"
export MPLBACKEND=Agg
```

Then launch the one controller:

```bash
python -u roihu_screen_run.py \
  --csv "$TEMPO_XRF_REPO/Campaign/roihu_new_parameters_20261118.csv" \
  --campaign-dir "$TEMPO_XRF_REPO/Campaign/roihu_400ev_20261118" \
  --workers 32 --concurrency 100
```

First-time setup must copy the generated CSV as described in the next section.
If that section already prepared the new plan, use its `--resume` command
instead of creating it again. The new path is the user's explicit storage
choice; the controller supports it without any code change.

This selects all records from the existing CSV (previously reported as 7,919)
and starts a **new** campaign. It reruns those configurations with the rebuilt
physics, rather than importing old results or old production batches. Do not
pass the old campaign directory: its frozen binary hash intentionally differs.
The new IDs overlap the old Roihu campaign; they are separate versions, not
additional unique configurations for a later combined dataset.

`--concurrency 100` means up to 100 cases, each requesting 32 CPUs and 32 GiB.
The user's 18 November association query confirmed `small` allows 100 running
jobs and 200 pending/running jobs; other jobs in that association share these
limits. Scheduler availability and additional limits can reduce actual running
concurrency. These are partial-node allocations, not 100 exclusive nodes. Change
case concurrency to suit the desired allocation; the default is four. The
earlier benchmark selected 32 transport workers per case. No new throughput
benchmark has been run.

For a small first run, use a different campaign directory and add `--count 1`
and `--concurrency 1`. To check preparation without requesting compute jobs,
add `--prepare-only`; run again with `--resume` to execute that prepared plan.

Detach with **Ctrl+B, then D**. Reconnect to the same login node where tmux was
started (the user is on `roihu-cpu-login4`), then reattach with:

```bash
tmux attach-session -t xrf-cuts
```

To stop this controller and its active requests, press **Ctrl+C** inside its
tmux session. The controller stops submitting rows and sends SIGTERM to its
active `srun` processes so Slurm terminates their tasks. Check `squeue -u "$USER"`
afterward; this is cancellation, not a scheduler pause. If a controller is
forcibly killed or a login node fails, inspect/cancel any remaining
`xrf-screen-*` jobs by their IDs before restarting. A worker or scheduler failure
also stops further requests and cancels other active requests; inspect its log
before resuming. Rejected configurations and cases hitting the photon cap keep
the existing worker's explicit outcomes and do not count as infrastructure errors.

Resume with the same environment and unchanged physics/Python implementation:

```bash
python -u roihu_screen_run.py \
  --campaign-dir "$TEMPO_XRF_REPO/Campaign/roihu_400ev_20261118" \
  --resume --concurrency 100
```

Resume uses the frozen CSV, worker count and numerical settings. Completed
checksum-verified cases and recorded configuration rejections are skipped;
unfinished cases reuse only validated production batches. Changed input/source/
binary/library hashes are refused. Per-case native logs and worker logs remain
available even if a terminal disconnects. Summary files are refreshed at start
and exit, not after every line of live output. A campaign lock prevents two controllers scheduling the
same directory at once.

## 5. Start fresh under Campaign and delete the old scratch tree

This is the user's explicit request. It deletes previous scratch campaigns,
including completed results. It does not move or reuse their absolute-path batch
records. The new plan uses the same generated parameter rows and rebuilt physics.

If the controller is running, press Ctrl+C inside its tmux session. Wait for it
to return to the prompt, then inspect `squeue -u "$USER"` and wait until the XRF
jobs have left the queue before deleting their working files. Any separately
submitted old XRF arrays must also have stopped. Do not stop unrelated jobs.

In the loaded Roihu environment, preserve the generated CSV first. Use a
non-overwriting copy and require byte-for-byte equality before preparing the
new plan. These are the newly generated configurations, not the repository's
older `final_sampling_parameters_fixed_density.csv`.

```bash
cp -pn /scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_3136346/new_parameters.csv \
  "$TEMPO_XRF_REPO/Campaign/roihu_new_parameters_20261118.csv"
cmp /scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_3136346/new_parameters.csv \
  "$TEMPO_XRF_REPO/Campaign/roihu_new_parameters_20261118.csv"
```

`cmp` must succeed (no output) before proceeding. Do not create the output
directory manually: the controller creates it and refuses an existing directory.

```bash
python -u /projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117/roihu_screen_run.py \
  --csv "$TEMPO_XRF_REPO/Campaign/roihu_new_parameters_20261118.csv" \
  --campaign-dir "$TEMPO_XRF_REPO/Campaign/roihu_400ev_20261118" \
  --workers 32 --concurrency 100 --prepare-only
```

Only after this prints `Prepared only; no jobs submitted` and the old XRF jobs
have stopped, remove the exact scratch tree the user authorized:

```bash
rm -r -- /scratch/project_2020793/tempo_xrf
```

Start execution from the newly prepared plan:

```bash
python -u /projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117/roihu_screen_run.py \
  --campaign-dir "$TEMPO_XRF_REPO/Campaign/roihu_400ev_20261118" \
  --resume --concurrency 100
```

New HDF5 data is saved in `Campaign/roihu_400ev_20261118/results/`; raw ROOT
batches, logs, inputs and run metadata are in that same campaign folder. No
source input, executable or runtime library for this new run is under the
deleted scratch tree. The generated `plan.json` records the copied project-side
CSV as its source. The controller and installation remain under `/projappl`.
If new-plan preparation fails, retain the scratch tree until that is resolved.

## 6. Local-style progress bars without restarting the running campaign

The original foreground controller streams raw Geant4 output from all cases.
The user requested the local campaign's compact progress bars and pooled batch
statistics instead. The standalone `cluster_jobs/roihu_progress.py` is a
read-only terminal view for the same campaign. It needs only Python's standard
library. Transfer that single file into the already extracted Roihu folder:

```text
/projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117/roihu_progress.py
```

Keep the original controller running in its tmux window. Press **Ctrl+B, then C**
to create another window, then run:

```bash
python3 /projappl/project_2020793/tempo_xrf/roihu_screen_run_20261117/roihu_progress.py \
  --campaign-dir /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/Campaign/roihu_results_8k_params
```

This is the user's actual chosen campaign name, as reported in their preparation
output. The view refreshes every three seconds and shows case totals and up to
eight unfinished cases with worker/log files, prioritizing cases with native
event counters. Use `--rows N` to show more cases. To focus on row 8 with a
single local-style bar and its saved batch summary, add `--row-index 8`.
`--once` prints one snapshot and exits. Switch tmux windows with **Ctrl+B, then
0** for the original controller and **Ctrl+B, then 1** for the view (assuming
these are the first two windows).

The view reads the actual `completed` counter published once per second by
the already transferred binary, and the worker's saved pooled `mean`, `se`,
`relative_se_percent`, `events` and `batches`. Each 250M-primary batch gets its
own bar; pooled statistics appear after successful batch analysis. Rates and
ETAs are based on completed-event changes observed since opening the view.
An initializing case has no fabricated progress, and a stale counter is labeled
with its last-update age. As of the 19 November correction, counters older than
15 seconds are explicitly labeled **Stale counter snapshot** and **Last recorded
batch**, without a live-rate estimate. Recent counters and initializing cases
are displayed before old snapshots, so cancelled low-index attempts do not
displace cases currently updating. Recent/stale counter counts are separate
from scheduler states; the file-only view cannot identify a queued job from an
old counter alone. Newer retries are selected rather than cancelled
attempts with larger old counters. Completed/rejected case records are cached
to limit repeated filesystem reads.

**Ctrl+C in this view closes only the view.** It does not stop simulation jobs.
Full warnings and errors remain in the original controller window and existing
logs; the view does not suppress toolkit warnings or certify their effects.
It does not query Slurm or verify HDF5 checksums, so an unfinished case with a
stale counter must not be assumed to be running. It does not write campaign
files, open ROOT/HDF5, submit/cancel jobs, change configuration or require any
binary rebuild, worker replacement, new plan or simulation restart.

Nine offline tests passed for real-counter selection instead of event IDs,
pooled-statistic formatting, selecting the latest retry, missing/invalid/stale
counters, stale labels and display ordering, distinct cap/precision/rejection
states, observed rates and Ctrl+C leaving every campaign file unchanged. The
user supplied a live snapshot of the original view on 19 November; the corrected
view has not yet been observed on live Roihu.

## Validation

Offline tests use simulated scheduler processes and tiny synthetic data. They
cover bounded concurrency and exactly-once row selection, both native and worker
output, stopping/cancellation, failure handling, source/binary prechecks, frozen
inputs, resume/checksum checks and changed-physics refusal. Existing campaign
tests cover statistical pooling, publication, primary-ID rebasing and batch
resume. This controller has not been exercised on live Roihu.

References: [CSC interactive usage](https://docs.csc.fi/computing/running/interactive-usage/),
[Slurm srun](https://slurm.schedmd.com/srun.html),
[CSC partitions](https://docs.csc.fi/computing/running/batch-job-partitions/),
[CSC notes on screen availability and tmux](https://docs.csc.fi/support/tutorials/roihu-data/#42-running-long-transfer-processes-safely).
