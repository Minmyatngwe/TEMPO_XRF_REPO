# TEMPO XRF cluster context

Last updated: 2026-10-02

Read this file before changing the frontend-to-cluster execution path. Keep it
current when cluster behavior, deployment paths, or verified assumptions change.

## Execution path

The quantitative-run path is:

1. `python_code/roboai_xrf_frontend/components/run_page.py` collects run and
   cluster settings and calls `RoboAiXrfSimulation.start_run()`.
2. `roboaixrf/main.py` writes `run.mac`, removes an older published
   `simulation.root`, and starts `cluster_jobs/ui_cluster_run.py`.
3. The cluster controller creates an immutable run directory below the compiled
   frontend run and submits `cluster_jobs/run_cluster.sbatch` as one gang-scheduled
   allocation covering every selected node. The controller passes the shared
   repository path explicitly because Slurm executes a spool copy of the batch
   script; deriving the repository from the batch script's `BASH_SOURCE` is invalid.
4. `run_cluster.sbatch` starts one concurrent `run_shard.sbatch` task per node.
   Each shard has its own folder, event count, random seeds, macro,
   viewer-output path, and `simulation.root`.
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
- Debug-partition compute nodes: `node-01-[001-004]` and
  `node-02-[001-004]` (eight total).
- Each node: 40 physical cores, 80 logical CPUs with Hyper-Threading, and
  191544 MiB reported to Slurm. Reported topology is two sockets, 20 physical
  cores per socket, and two hardware threads per core.
- Per-node job memory request: `--mem=185000`.
- Rocky Linux 9.8; Slurm 26.05.4; Geant4 11.4.2 with multithreading.
- Compute nodes reportedly use configless Slurm through
  `--conf-server=192.168.10.3:6817`, with `slurmd -Z` in the latest setup.
- Shared NFS root: `/srv/cluster`.
- Shared Geant4: `/srv/cluster/software/geant4-11.4.2`.
- Simulation executable: `geant4_code/build/sim`.
- Frontend: `python_code/roboai_xrf_frontend`.
- Reported management virtualenv: `/home/mnode/TEMPO_XRF_REPO/.venv`.

## Laptop verification on 2026-10-02

The laptop is on `front` at `a623fc9`, matching `origin/front`, with pre-existing
modified and untracked cluster work. The custom files are present locally:

- `cluster_jobs/ui_cluster_run.py`
- `cluster_jobs/run_shard.sbatch`
- `cluster_jobs/combine_shards.py`
- `cluster_jobs/patch_ui.py`
- patched `roboaixrf/main.py`
- patched `python_code/roboai_xrf_frontend/components/run_page.py`
- patched `python_code/roboai_xrf_frontend/builder.py`

Historical five-shard run directories and logs are also present locally and show
successful runs on the shared `/srv/cluster/TEMPO_XRF_REPO` path.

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
a regression test that executes it from a simulated spool path. Do not submit more
work until this fix is deployed and controller query behavior is restored.

## Outstanding uncertainties

- The final active Slurm memory default on management has not been queried. The
  new launcher explicitly overrides it with `--mem=185000` per node.
- The exact node topology and Slurm CPU-binding result for 40 versus 80 workers
  must be captured from a real allocation.
- The active `roboaixrf` module may resolve inside the management virtualenv and
  may contain edits not present in this checkout. Inspect `roboaixrf.__file__`
  and diff it before deployment; do not overwrite an unverified virtualenv copy.
- Maximum throughput at 40 versus 80 workers is a measurement question. Use the
  checked-in paired benchmark and record its JSON result here after it is run.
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

## Implemented cluster behavior

- The UI discovers expanded node names from the `debug` partition with `sinfo`.
  `TEMPO_XRF_CLUSTER_NODES` can override the inventory. The documented eight
  nodes are only a fallback, so future Slurm nodes appear without code changes.
- Single-node and distributed modes both use the same validated controller path.
- A distributed job requests all selected nodes together with one task per node,
  so shards start concurrently on distinct nodes rather than relying on array-job
  placement.
- For `N` shards, shard `i` receives
  `total // N + (i < total % N)` events. No zero-event shards are created.
- Each shard receives a unique adjacent seed pair derived from a recorded seed
  base. Benchmark pairs reuse the same seed base for 40 and 80 workers.
- Every node requests `--mem=185000`. Up to 40 workers uses
  `--hint=nomultithread`; 41–80 uses `--hint=multithread`; the requested Geant4
  workers and Slurm `--cpus-per-task` are identical. The `srun` step applies
  `--cpu-bind=verbose,threads`, and each marker records its observed Linux CPU
  affinity.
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

Validated on the laptop on 2026-10-02:

```bash
python3 -m unittest -v tests.test_cluster_jobs
python3 -m compileall -q cluster_jobs roboaixrf/main.py \
  python_code/roboai_xrf_frontend/components/run_page.py tests
bash -n cluster_jobs/run_cluster.sbatch cluster_jobs/run_shard.sbatch
git diff --check
```

All 14 unit/integration tests passed. The tests cover eight-node fallback and
future-node override discovery, exact event division, independent seeds,
40/80 CPU and memory flags, one-task-per-node submission, success-marker gating,
an end-to-end shard macro rewrite with a fake simulator, and execution of the
controller from a simulated Slurm spool path. This laptop has no Slurm client, so
a real allocation still requires management.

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
  'source /home/mnode/TEMPO_XRF_REPO/.venv/bin/activate && cd /srv/cluster/TEMPO_XRF_REPO/python_code/roboai_xrf_frontend && python -c "import builder, roboaixrf; print(builder.__file__); print(roboaixrf.__file__)"'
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
  ./tests/test_cluster_jobs.py \
  mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/
```

After reviewing the itemized diff, repeat without `--dry-run`. This intentionally
does not deploy `python_code/roboai_xrf_frontend/builder.py`: it had pre-existing
laptop edits and the active management/package version is unverified.

Validate on management without submitting work:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source /home/mnode/TEMPO_XRF_REPO/.venv/bin/activate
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
virtualenv at `/home/mnode/TEMPO_XRF_REPO/.venv` when present, and starts the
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
source /home/mnode/TEMPO_XRF_REPO/.venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}
exec python -m streamlit run main.py
```

If it is managed by systemd, first identify the existing unit with
`systemctl --user --type=service | rg -i 'streamlit|tempo|xrf'`, add the same
`PYTHONPATH` to that unit's environment, then restart that existing unit. Do not
invent a new unit or overwrite the virtualenv package.

## Eight-node smoke test

Use a frontend run directory that already contains compiled `config.json` and
`run.mac`. The smoke test discovers all current `debug` nodes, requests them in a
single allocation, runs 100 events per node with 40 workers, refuses partial
publication, and verifies that every selected node produced one successful shard:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source /home/mnode/TEMPO_XRF_REPO/.venv/bin/activate
export PYTHONPATH=/srv/cluster/TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}
python cluster_jobs/cluster_smoke_test.py \
  python_code/roboai_xrf_frontend/runs/full_xrf_example \
  --events-per-node 100 --workers 40
```

The command prints the artifact directory. Inspect `run_manifest.json`,
`combined_response.json`, and each `logs/slurm-<job>_<task>.log`; the first shard
line records node, event count, worker count, allocated CPUs, affinity, and seeds.

## Repeatable 40-versus-80 benchmark

Run both modes on the same exclusive node, with identical paired seeds and event
counts. Three repetitions alternate the order to reduce warm-cache and thermal
bias. The measured interval includes Geant4 initialization, event transport, and
ROOT writing, but excludes Slurm queue time and the later cross-shard merge:

```bash
cd /srv/cluster/TEMPO_XRF_REPO
source /home/mnode/TEMPO_XRF_REPO/.venv/bin/activate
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

No valid 40-versus-80 result exists yet. Management SSH authentication prevented
deployment and measurement from this session. Add the benchmark JSON path, median
rates, ratio, chosen worker count, node, and date here after running it.
