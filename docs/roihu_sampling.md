# Generate additional parameters on Roihu

Update: the user reported 7,919 new configurations from generation job 3136346.
For submitting all cases after the full array specification was rejected, use
[the grouped campaign launcher](roihu_grouped_campaign.md). It reuses the valid
prepared campaign rather than running preparation again.

Prepared on 16 November 2026. The user chose to leave all 3,517 configurations
in the existing management CSV assigned to the local campaign, and generate
additional configurations on Roihu. No local job was cancelled and no Roihu
job was submitted while preparing this workflow.

The existing Roihu installation was already recorded as working. This workflow
adds a separate generation directory; it does not replace that installation,
its patched Geant4 library, or any frozen campaign.

## Transfer

The prepared archive is:

```text
/srv/cluster/TEMPO_XRF_REPO/roihu-transfer-hwXvdL/roihu_parallel_generation_20261116.tar.gz
```

It contains a snapshot of `Campaign/sampling.py`, the 3,517 locally assigned
rows as `local_assigned.csv`, the portable generation helper and batch script,
this guide and hashes. It contains no virtual environment, binary, ROOT files
or previous campaign outputs.

Use the management VS Code Explorer to download the archive to Windows Downloads.
Then run in **Windows PowerShell** using the existing CSC key and a valid
certificate:

```powershell
scp -o IdentitiesOnly=yes -o CertificateFile="$env:USERPROFILE\.ssh\cert.pub" -i "$env:USERPROFILE\.ssh\csc_roihu" "$env:USERPROFILE\Downloads\roihu_parallel_generation_20261116.tar.gz" guptaaks@roihu-cpu.csc.fi:/scratch/project_2020793/tempo_xrf/
```

Uploading by dragging the downloaded archive into the same directory in the
Roihu VS Code Explorer is another option. The management node itself has no
internet connection.

## Generate on a compute node

Run the following in the **Roihu terminal**, from the existing scratch workspace:

```bash
cd /scratch/project_2020793/tempo_xrf
tar -xzf roihu_parallel_generation_20261116.tar.gz --keep-old-files
cd parallel_generation_20261116
sha256sum --check SHA256SUMS
sbatch --test-only roihu_sampling.sbatch "$PWD" 45000 43
sbatch roihu_sampling.sbatch "$PWD" 45000 43
```

Run the submission command only if the scheduling check passes. The two numbers
are **candidate count** and **random seed**. `45000` candidates do not guarantee
45,000 accepted configurations. Change that count before submission if needed.
Seed 43 differs from the copied sampler's original seed 42.

The script uses the existing project, `small` partition, Python module and
`.venv_roihu` recorded in the Roihu deployment guide. It requests 32 CPUs and
64 GiB for up to 24 hours. `SLURM_CPUS_PER_TASK` controls the number of Python
worker processes, so an overridden CPU request also changes actual parallelism.
The original single-process package remains separate and is not overwritten.
The earlier `--test-only` output was a scheduling estimate, not a submitted job.

The parallel driver constructs one global Latin-hypercube design and makes all
material/composition random choices in the original sequential order. Workers
evaluate independent spectrum, transmission and bulk-thickness calculations.
Ordered collection preserves accepted-row order. It does not split the requested
45,000-candidate design into independent smaller designs or change seeds by worker.
Only the parent writes CSV files; a worker failure prevents final publication.

Thirty-two CPUs is a starting allocation, not a demonstrated sampling optimum.
Actual sampling performance on Roihu has not yet been measured. Import/startup,
serial preparation, memory use and queue waiting limit scaling; the earlier
Geant4 transport benchmark does not measure parameter-generation speed. The
request can be changed before submission, for example to 64 CPUs and 128 GiB:

```bash
sbatch --test-only --cpus-per-task=64 --mem=128G roihu_sampling.sbatch "$PWD" 45000 43
```

Use the same overrides on actual submission only if that scheduling check passes
and the resource request is appropriate for the available allocation. More CPUs
do not guarantee an earlier finish. No whole-cluster allocation is required.

The log appears as `xrf-parameters-JOBID.log`. Follow it with:

```bash
tail -f xrf-parameters-JOBID.log
```

Replace `JOBID` with the number printed by `sbatch`. A new
`generated_JOBID/` directory retains:

- A private sampler with only candidate count, seed and output path overridden.
- A private parallel driver, its hash and the requested worker count.
- Snapshots of exclusion CSVs and their hashes.
- `raw_parameters.csv`: accepted configurations before duplicate removal.
- `new_parameters.csv`: final new configurations, with no exact physical matches
  to the supplied local-assignment snapshot or other generated rows.
- `generation.json`: parameters, package versions, hashes and final counts.

The helper compares physical settings and composition rather than simulation
IDs. Decimal spellings such as `50` and `50.0`, and JSON key ordering, do not
create different configurations. It ignores bookkeeping and thickness-diagnostic
columns. It rejects a physical-column schema mismatch. This is exact parameter
matching, not a claim that distinct numerical inputs are physically equivalent.

New simulation IDs start at **3517**, after the maximum local ID of 3516. Shard
and row labels are recalculated with 1,000 rows per shard. The original sampler,
local CSV, local outputs and existing Roihu campaigns are not changed. No rows
are discarded merely because they occupy the first 3,517 positions in a new CSV.

## Prepare simulations from the generated CSV

After the generation job has completed, set the job-specific path and load the
existing Roihu environment:

```bash
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
export TEMPO_XRF_GEANT4_SETUP=/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh
module load python-data/3.12-14.10
source "$TEMPO_XRF_GEANT4_SETUP"
source "$TEMPO_XRF_REPO/.venv_roihu/bin/activate"
export PYTHONPATH="$TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}"
export MPLBACKEND=Agg
generation_dir=/scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_JOBID
python -c 'import json,sys; p=json.load(open(sys.argv[1])); assert p["status"] == "complete"; print(json.dumps(p["result"], indent=2))' "$generation_dir/generation.json"
```

Replace `JOBID`. Verify a `complete` status and the reported new-row count. Then
freeze that generated CSV into a **new** campaign directory:

```bash
case_count=$(python -c 'import csv,sys; print(sum(1 for _ in csv.DictReader(open(sys.argv[1], newline=""))))' "$generation_dir/new_parameters.csv")
new_campaign="$generation_dir/simulation_campaign"
python "$TEMPO_XRF_REPO/cluster_jobs/roihu_campaign.py" prepare \
    --csv "$generation_dir/new_parameters.csv" \
    --campaign-dir "$new_campaign" \
    --count "$case_count" --workers 32 --concurrency 4
```

Preparation submits no jobs. The 32-worker setting comes from the earlier Roihu
transport benchmark and is separate from the one-CPU sampling job. This runner
retains its existing 0.4% total-spectrum relative-SE target, 250M-primary batches
and strict 3B-primary cap. It does not use the separate 5% ROI-adaptive policy.

Use the new campaign's task zero as a production-policy pilot:

```bash
sbatch --test-only --array=0%1 "$new_campaign/run.sbatch"
sbatch --array=0%1 "$new_campaign/run.sbatch"
```

This task reads row zero of the new CSV, whose simulation ID is 3517 or higher.
It does not run local simulation ID zero. Inspect the pilot before starting a
larger wave. The recorded project association allowed 200 pending/running array
tasks, so do not submit the generated full array when it exceeds available
submission capacity. With no other active tasks and at least 200 new cases, a
subsequent example is indices `1-199%4`; adapt the final index to the actual
case count. A `%4` throttle controls running tasks, not the submission limit.
See `docs/roihu_campaign.md` for monitoring, bounded waves and resuming failures.

## Additional generation rounds

For another round, use a different seed, a new output directory, and exclude both
the local-assignment snapshot and every earlier Roihu generation CSV. The helper
accepts repeated `--exclude-csv` arguments and starts IDs after the maximum in
all supplied files. Repeating the default batch submission alone excludes only
the bundled local CSV; it does not automatically discover previous Roihu rounds.

Run this command only inside a suitable compute allocation:

```bash
python roihu_sampling.py \
    --sampler sampling.py \
    --exclude-csv local_assigned.csv \
    --exclude-csv generated_PREVIOUS_JOBID/new_parameters.csv \
    --output-dir next_generation \
    --candidates 45000 --seed 44 --workers "$SLURM_CPUS_PER_TASK"
```

## Verification

Nine offline tests covered matching despite changed IDs/composition ordering,
deduplication, ID offsets across exclusions, schema rejection, overwrite
protection and a real lightweight generation subprocess using a synthetic sampler.
The helper also rejected all 3,517 rows when the actual local CSV was supplied
as both candidate data and exclusion data. No physical simulation or live Roihu
sampling was performed for this change. The parallel check compared the actual
sampler's original serial output with a two-process run on a small candidate
design, including exact CSV equality. This was a software-consistency check,
not a Roihu speed or memory benchmark. Batch-script checks also confirmed that
an explicitly supplied bundle path works when the script is spooled, that the
worker count follows `SLURM_CPUS_PER_TASK`, and that oversubscription is rejected.
