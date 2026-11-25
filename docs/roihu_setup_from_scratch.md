# TEMPO XRF on CSC Roihu: complete setup and deployment record

Recorded: 11 November 2026. Account: `guptaaks`. Project: `project_2020793`
(**XRF-simulation**).

This guide records the deployment from Windows PowerShell and the existing
management-server checkout through to the first production array. It includes
the commands that worked, the problems encountered, their fixes, and the last
reported job states. Roihu results below were supplied from the user's Roihu
terminal; they were not observed through a direct management-to-Roihu connection.

The deployment is a command-line simulation campaign, **not** a deployed
Streamlit frontend. No Vite server, browser geometry viewer, GPU workload, or
detector-noise production pass was started by this procedure. The attached
`file_add_noise_sim.py` snapshots were not edited or used as the campaign launcher.

For a new installation, follow the setup sections in order. The null-secondary
patch is deliberately placed **before** the first Geant4 build here. Historically,
it was initially omitted and applied only after the first smoke test crashed;
that troubleshooting history is retained below. For the already-running
deployment, use the monitoring sections instead of repeating installation or
preparation: the campaign freezes source, binary, library and package versions.

## 1. The three machines and their roles

The transfer route was:

```text
Management-server source checkout
    -> download through the existing management VS Code connection
Windows laptop: C:\Users\gupta\Downloads
    -> scp using the Windows private key and CSC certificate
Roihu: /projappl/project_2020793/tempo_xrf
    -> Slurm compute jobs
Roihu results: /scratch/project_2020793/tempo_xrf
```

| Location | Role |
| --- | --- |
| Management: `/srv/cluster/TEMPO_XRF_REPO` | Existing working source and parameter CSV; offline installation left intact |
| Windows: `C:\Users\gupta` | SSH key/certificate, PowerShell, VS Code, intermediate archive downloads |
| Roihu login: `roihu-cpu.csc.fi` | File transfer, software setup and job submission |
| Roihu compute nodes | Geant4 builds and simulation jobs submitted through Slurm |

Connecting VS Code to Roihu did not copy the repository automatically. Also,
the chat doing the preparation still had the management checkout as its workspace.

## 2. Connect from Windows PowerShell

### Existing keys

The SSH key pair had already been generated before this session. We did not
generate a replacement pair. The useful files on Windows were:

```text
C:\Users\gupta\.ssh\csc_roihu           private key
C:\Users\gupta\.ssh\csc_roihu.pub       corresponding public key
C:\Users\gupta\.ssh\cert.pub            freshly signed CSC SSH certificate
```

There was also an unrelated `id_ed25519` pair. Initially selecting that pair
was one reason authentication failed. The private key stayed on Windows; it
was not uploaded to Roihu or included in any transfer archive.

In PowerShell, Windows environment variables use `$env:`:

```powershell
echo $env:USERPROFILE
Get-ChildItem "$env:USERPROFILE\.ssh" -Name
```

The first command returned `C:\Users\gupta`. `echo $USERPROFILE` returned
nothing because that is not the PowerShell environment-variable syntax.

### Correct host and signed certificate

The successful login command was:

```powershell
ssh -o IdentitiesOnly=yes -o CertificateFile="$env:USERPROFILE\.ssh\cert.pub" -i "$env:USERPROFILE\.ssh\csc_roihu" guptaaks@roihu-cpu.csc.fi
```

The earlier `roihu.csc.fi` hostname timed out. Use the CPU login host above
for this CPU simulation; `login.roihu.csc.fi` was also an earlier incorrect
suggestion, not a verified endpoint used for the deployment.

Roihu authentication required a signed certificate in addition to the key pair.
In [MyCSC](https://my.csc.fi), the renewal sequence was **Profile -> SSH PUBLIC
KEYS -> three-dot menu beside the matching key -> Sign and download SSH
certificate**. CSC certificates are valid for 24 hours. See
[CSC's certificate instructions](https://docs.csc.fi/computing/connecting/ssh-keys/#signing-public-key).

The first certificate, named `csc_roihu-cert.pub`, showed:

```text
Key ID: "guptaaks"
Valid: from 2026-11-07T23:36:25 to 2026-11-08T23:37:25
Principals: guptaaks
```

It had expired before the 10 November connection attempt. The new certificate
was downloaded as `cert.pub`; Windows Explorer displayed it as `cert` because
known filename extensions were hidden. Its Microsoft Publisher file association
did not mean it was a Publisher document.

To inspect a certificate without showing the private key:

```powershell
ssh-keygen -L -f "$env:USERPROFILE\.ssh\cert.pub"
```

The certificate's principal should match `guptaaks`, and its validity interval
must include the current time. Renewing the certificate does not require a new
private key. For an existing live SSH session, certificate expiry is principally
a concern when making a new authenticated connection.

### SSH troubleshooting used during setup

```powershell
ssh -v -o ConnectTimeout=15 -o IdentitiesOnly=yes -o CertificateFile="$env:USERPROFILE\.ssh\cert.pub" -i "$env:USERPROFILE\.ssh\csc_roihu" guptaaks@roihu-cpu.csc.fi
```

Interpret the failures by stage:

- **Connection timed out:** the connection did not reach SSH authentication;
  verify the host and network path.
- **Permission denied (publickey):** SSH reached the server, but authentication
  failed. In this deployment we corrected the key selection and expired certificate.
- **Certificate file ... type -1 / No such file:** the supplied certificate
  path did not exist, as happened with `id_ed25519-cert.pub`.

The first connection also displayed a server-host authenticity prompt. The user
accepted it and OpenSSH stored the host key in `known_hosts`. For future new-host
prompts, compare against CSC's published host information before accepting.

## 3. Connect VS Code directly to Roihu

In **Windows VS Code**, use **Ctrl+Shift+P -> Remote-SSH: Open SSH Configuration
File** and add this entry to the Windows SSH configuration:

```sshconfig
Host roihu
    HostName roihu-cpu.csc.fi
    User guptaaks
    IdentityFile C:/Users/gupta/.ssh/csc_roihu
    CertificateFile C:/Users/gupta/.ssh/cert.pub
    IdentitiesOnly yes
```

Then choose **Remote-SSH: Connect to Host -> roihu**. The remote Explorer showed
`guptaaks [SSH: roihu]`. **Terminal -> New Terminal** in that window opens a
Roihu shell, not Windows PowerShell.

Keep the existing management-server VS Code window available for downloading
the source archives. If reconnecting fails later, first check whether the CSC
certificate needs renewing at the same Windows path.

## 4. Verify the project and create directories on Roihu

**Run in the Roihu terminal:**

```bash
whoami
hostname
csc-projects
csc-workspaces
```

The observed account was `guptaaks` and the first login was
`roihu-cpu-login1`; later sessions used `roihu-cpu-login3`. Both are login
nodes behind the CPU login service.

The reported project resources were:

| Item | Reported allocation at setup |
| --- | --- |
| Project | `project_2020793`, XRF-simulation |
| CPU billing units | 606,000 initially remaining |
| GPU billing units | 1,000 initially remaining; not used by this campaign |
| Storage billing units | 303,000 initially remaining |
| Personal home | `/users/guptaaks`, 15 GB |
| Project application area | `/projappl/project_2020793`, 15 GB |
| Scratch | `/scratch/project_2020793`, 250 GB, reported 180-day cleanup |

The `Project pepr_guptaaks is not accessible` message referred to a different
project. The XRF-simulation project was accessible. These are initial balances
and quotas, not a claim about current usage. Check `csc-workspaces` and
`csc-projects` again when needed.

Create the deployment directories:

```bash
mkdir -p /projappl/project_2020793/tempo_xrf/software
mkdir -p /scratch/project_2020793/tempo_xrf
```

The application area holds installed software and source. Scratch holds build
trees, simulation outputs and logs. Scratch cleanup means it is not a permanent
archive for completed results.

## 5. Transfer the source from management through Windows

### What was packaged

The working source existed only on management. We prepared these archives in
`/srv/cluster/TEMPO_XRF_REPO/roihu-transfer-hwXvdL`:

| Archive | Approximate size | Purpose |
| --- | ---: | --- |
| `tempo_xrf_source.tar.gz` | 1.5 MB | Core Python and C++ source, cluster scripts, supporting files and parameter CSV |
| `roihu_smoke_setup.tar.gz` | 2.9 KB | First Roihu smoke-test scripts |
| `roihu_campaign_setup.tar.gz` | 14 KB | Campaign launcher, updated smoke helper, benchmark, tests and operations guide |

The packages excluded management virtual environments, installed Geant4, native
build directories, `node_modules`, Python caches and campaign simulation outputs.
Native libraries and Python environments were recreated on Roihu.

The base archive specifically included
`Campaign/final_sampling_parameters_fixed_density.csv`, `old_run_cluster.py`
and `geant4_preflight.py`. The Roihu launcher needs that CSV and the campaign's
factory definitions; the standalone noise script alone is not sufficient.

These archive paths are a deployment record, not guaranteed permanent download
locations. Retain the archives or recreate them from a known source snapshot
for a future installation. New code must also include the separately added
[Roihu scripts](../cluster_jobs/roihu_campaign.py).

### Why direct scp from the laptop did not work

This attempted Windows command timed out:

```powershell
scp mnode@192.168.10.3:/srv/cluster/TEMPO_XRF_REPO/roihu-transfer-hwXvdL/tempo_xrf_source.tar.gz "$env:USERPROFILE\Downloads\"
```

The laptop could not reach that management private address from its current
network. The working route was to use the already-established management VS
Code connection: find the archive in Explorer, right-click **Download**, and
save it to Windows Downloads. No management internet connection was required.

### Upload from Windows to Roihu

**Run in Windows PowerShell, not inside the remote Linux terminal:**

```powershell
scp -o IdentitiesOnly=yes -o CertificateFile="$env:USERPROFILE\.ssh\cert.pub" -i "$env:USERPROFILE\.ssh\csc_roihu" "$env:USERPROFILE\Downloads\tempo_xrf_source.tar.gz" guptaaks@roihu-cpu.csc.fi:/projappl/project_2020793/tempo_xrf/
```

**Then run on Roihu:**

```bash
cd /projappl/project_2020793/tempo_xrf
mkdir -p TEMPO_XRF_REPO
tar -xzf tempo_xrf_source.tar.gz -C TEMPO_XRF_REPO
```

In the Roihu VS Code window, **File -> Open Folder**:

```text
/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
```

The two supplemental archives were downloaded through management VS Code and
uploaded with the same `scp` options, substituting the archive filename. They
were extracted **at the repository root**:

```bash
cd /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
tar -xzf ../roihu_smoke_setup.tar.gz
tar -xzf ../roihu_campaign_setup.tar.gz
```

Historically, these supplements arrived later as their scripts were prepared.
The campaign supplement intentionally updates the earlier smoke helper. Do not
extract an older supplement over newer code after preparing a frozen campaign.

## 6. Discover software on Roihu

**Run on Roihu:**

```bash
module spider geant4
module spider gcc
module spider cmake
module spider python-data/3.12-14.10
command -v gcc g++ cmake python3 apptainer
```

No Geant4 module was found under either `Geant4` or `geant4`. The compiler in
the observed application configuration was GNU 15.2.0. CMake 3.31.11 and the
Python Data 3.12-14.10 environment were available. The generic `python/python`
module explicitly described itself as a placeholder rather than a full
scientific Python environment, so we selected Python Data.

We installed private dependencies under the project, without administrator
access or changes to the working management installation. The download and
package-install commands below run on **Roihu**, not the offline management node.

## 7. Download Geant4 11.4.2

**Run on the Roihu login node:**

```bash
module load cmake/3.31.11
mkdir -p /scratch/project_2020793/tempo_xrf/build
cd /scratch/project_2020793/tempo_xrf/build

curl -fL --connect-timeout 20 --max-time 300 --retry 2 \
  https://github.com/Geant4/geant4/archive/refs/tags/v11.4.2.tar.gz \
  -o geant4-v11.4.2.tar.gz &&
tar -xzf geant4-v11.4.2.tar.gz
```

The first CERN GitLab download attempt stalled at zero bytes; the official
GitHub mirror downloaded about 35.8 MB successfully. The GitHub archive extracts
to **`geant4-11.4.2`**, without the `v`, even though our archive filename contains
`v11.4.2`. This directory-name difference matters for `cmake -S`.

Source reference: [Geant4 11.4.2 download page](https://geant4.org/download/11.4.2.html).

## 8. Apply the required directional-splitting patch

This application requires the user's existing null-secondary guard in
`G4EmBiasingManager::ApplyDirectionalSplitting`. Apply it to the private Roihu
Geant4 source before building a new installation:

```bash
cd /scratch/project_2020793/tempo_xrf/build/geant4-11.4.2

patch --backup --forward -p1 <<'PATCH'
--- a/source/processes/electromagnetic/utils/src/G4EmBiasingManager.cc
+++ b/source/processes/electromagnetic/utils/src/G4EmBiasingManager.cc
@@ -520,2 +520,5 @@
       for (std::size_t kk=0; kk<tmpSecondaries.size(); ++kk) {
+        if (tmpSecondaries[kk] == nullptr) {
+          continue;
+        }
         if (tmpSecondaries[kk]->GetParticleDefinition() == theGamma) {
PATCH
```

The resulting C++ loop starts with:

```cpp
for (std::size_t kk=0; kk<tmpSecondaries.size(); ++kk) {
    if (tmpSecondaries[kk] == nullptr) {
        continue;
    }
    if (tmpSecondaries[kk]->GetParticleDefinition() == theGamma) {
        // Existing directional-splitting implementation continues here.
    }
}
```

The patch command creates a backup. If it reports a failed hunk or an already
applied/reversed patch, inspect the source instead of blindly applying it again.
This is the specific user-supplied fix; it does not disable interaction biasing
or secondary splitting, and is not a claim that upstream Geant4 contains it.

The user also described an existing installer applying the patch through
`python3 ./TEMPO_XRF_REPO/python_code/script.py geant4-v11.4.2`. That installer
was not used or verified in this transfer; the manual source patch above was
the Roihu recovery procedure. Do not assume that script exists in the archive.

## 9. Configure, build and install Geant4

**Configure on the Roihu login node:**

```bash
cd /scratch/project_2020793/tempo_xrf/build
module load cmake/3.31.11

cmake -S geant4-11.4.2 -B geant4-build \
  -DCMAKE_INSTALL_PREFIX=/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2 \
  -DCMAKE_BUILD_TYPE=Release \
  -DGEANT4_BUILD_MULTITHREADED=ON \
  -DGEANT4_INSTALL_DATA=ON \
  -DGEANT4_USE_SYSTEM_EXPAT=OFF
```

The options enable multithreading and arrange installation of physics datasets,
and use Geant4's bundled Expat. No Qt/OpenGL GUI was enabled. Configuration
success is indicated by `Build files have been written to .../geant4-build`.
Dataset downloading occurs as required by the generated build; configuration
success alone does not prove datasets are installed. The later passing native
smoke test established that the datasets needed for that test were available.

**Submit compilation on a compute node:**

```bash
sbatch --account=project_2020793 \
  --partition=small --job-name=build-geant4 \
  --ntasks=1 --cpus-per-task=8 --mem=16G \
  --time=02:00:00 --output=geant4-build-%j.log \
  --wrap='module load cmake/3.31.11 && cmake --build /scratch/project_2020793/tempo_xrf/build/geant4-build --parallel 8 && cmake --install /scratch/project_2020793/tempo_xrf/build/geant4-build'
```

The initial historical Geant4 build was job **2978097** and completed in
**13 minutes 22 seconds**, exit `0:0`. Its unpatched build was later rebuilt
with the guard. Do not start a second concurrent build into the same build tree.

Verify after the job completes:

```bash
source /projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh
geant4-config --version
```

The reported version was **11.4.2**. Source this project-specific setup in every
native run environment. Do not use the management server's `/srv/cluster/software`
path on Roihu. See [Geant4's build guide](https://geant4.web.cern.ch/documentation/dev/ig_html/InstallationGuide/installguide.html).

## 10. Install nlohmann JSON and build the XRF executable

**Run on Roihu:**

```bash
cd /scratch/project_2020793/tempo_xrf/build

curl -fL --connect-timeout 20 --retry 2 \
  https://github.com/nlohmann/json/archive/refs/tags/v3.11.3.tar.gz \
  -o json-3.11.3.tar.gz &&
tar -xzf json-3.11.3.tar.gz

cmake -S json-3.11.3 -B json-build \
  -DJSON_BuildTests=OFF \
  -DCMAKE_INSTALL_PREFIX=/projappl/project_2020793/tempo_xrf/software/json &&
cmake --install json-build
```

This is the C++ JSON dependency, not a Python JSON package. Next, configure XRF:

```bash
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO

cmake -S "$TEMPO_XRF_REPO/geant4_code" \
  -B "$TEMPO_XRF_REPO/geant4_code/build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2;/projappl/project_2020793/tempo_xrf/software/json"
```

CMake reported GNU 15.2.0, Geant4 11.4.2 and nlohmann_json 3.11.3. Build it:

```bash
sbatch --account=project_2020793 \
  --partition=small --job-name=build-xrf \
  --ntasks=1 --cpus-per-task=8 --mem=16G \
  --time=00:30:00 --output=xrf-build-%j.log \
  --wrap='module load cmake/3.31.11 && source /projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh && cmake --build /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/geant4_code/build --parallel 8'
```

Historical XRF build **2978936** completed in **5 seconds** with
`[100%] Built target sim`. The runtime executable is:

```text
/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/geant4_code/build/sim
```

Do not copy a management binary in place of this native Roihu build. The
top-level repository `build/` is not the runtime build directory.

## 11. Set up Python and verify imports

**Run on Roihu for a new environment:**

```bash
module load python-data/3.12-14.10
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
cd "$TEMPO_XRF_REPO"

python3 -m venv --system-site-packages .venv_roihu
source .venv_roihu/bin/activate

python -m pip install "pydantic>=2,<3" spekpy uproot h5py numba xraylib pandas numpy scipy matplotlib plotly tqdm

export PYTHONPATH="$TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}"
export MPLBACKEND=Agg

python -c "import roboaixrf, spekpy, uproot, h5py, numba, xraylib; print('Imports OK'); print(roboaixrf.__file__)"
```

The check returned:

```text
Imports OK
/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/roboaixrf/__init__.py
```

The pip output explicitly recorded SpekPy **2.5.4**, uproot **5.7.7**,
xraylib **4.3.0**, awkward **2.14.0** and awkward-cpp **57**. Other packages
were inherited or satisfied by the selected environment; the campaign plan
records versions of its principal numerical dependencies.

`roboaixrf` has no installable project metadata in this checkout. It is imported
through `PYTHONPATH`; `pip install roboaixrf` was not the deployment method.
`MPLBACKEND=Agg` supports noninteractive plotting. The application still needs
SpekPy for the source spectrum even when not running detector noise.

This uses CSC's documented
[Python Data virtual-environment workflow](https://docs.csc.fi/apps/python-data/).
Reload the same module before activating this environment in later sessions
and jobs; do not assume the venv alone reproduces its module-provided packages.
Do not upgrade packages after freezing an active campaign.

## 12. Smoke test, historical crash and recovery

The [smoke batch script](../cluster_jobs/roihu_smoke.sbatch) requests two CPUs,
8 GiB and 15 minutes in `test`. It compiles the first parameter's configuration
and source spectrum, runs **1,000 primary photons**, and validates ROOT output.
It does not run the full campaign or publish production HDF5.

```bash
sbatch /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/cluster_jobs/roihu_smoke.sbatch
```

### What failed before the Geant4 patch

Initial smoke **2979259** failed with exit `1:0`. Python imports and source
preparation succeeded, but the native subprocess died with `SIGSEGV`. Its
separate log was:

```text
/scratch/project_2020793/tempo_xrf/smoke-2979259/geant4.log
```

A native GDB job, **2979323**, reproduced the failure outside the Python
container. The crashing worker's backtrace began:

```text
G4EmBiasingManager::ApplyDirectionalSplitting(..., G4ParticleChangeForGamma*)
G4VEmProcess::PostStepDoIt(...)
G4BiasingProcessInterface::PostStepDoIt(...)
```

`thread apply all bt` also printed healthy threads waiting in libc or doing
multiple scattering. Those were not alternative identified crash causes.
We isolated **Thread 2**, which had received `SIGSEGV`, before selecting the fix.
A further debug-symbol build was submitted as **2979578** and then superseded
by the known patch procedure. Its final scheduler state was not supplied.

The user supplied the existing null-secondary patch in section 8. We instructed
cancellation of the unpatched debug build and waiting for it to leave the queue
before rebuilding the same source tree. Patched Geant4 reinstall plus XRF
rebuild was job **2979639**. Rebuilding only the application would not replace
the faulty installed Geant4 library.

### Successful validation after patching

Repeated smoke **2980022** completed with exit `0:0` in **10 seconds**:

```text
SMOKE TEST PASSED: /scratch/project_2020793/tempo_xrf/smoke-2980022; entries=1.0
```

That was the original printed ROOT entry count; the later helper formats it
as an integer. It means one recorded tree entry, not that only one primary
photon ran. The requested primary count was 1,000. Detected entries and primary
events are different quantities.

The smoke check verifies software transport/output, not full geometry validity,
experimental calibration, or numerical convergence. The recovery kept both
interaction biasing and secondary splitting enabled.

## 13. Benchmark worker counts

After installing the campaign supplement, submit:

```bash
sbatch /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/cluster_jobs/roihu_benchmark.sbatch
```

Benchmark job **2980467** reserved 32 CPUs and 16 GiB in `test`. It ran the first
parameter at **8, 16 and 32 workers**, three repetitions of **1M photons** each:
**nine million benchmark photons total**. These events are not counted in the
production campaign.

| Workers | Repetitions | Median transport seconds | Photons/second | ROOT bytes per 1M photons |
| --- | ---: | ---: | ---: | ---: |
| 8 | 3 | 9.317 | 107,331.0 | 64,866 |
| 16 | 3 | 5.494 | 182,005.4 | 69,854 |
| 32 | 3 | 3.496 | 286,013.6 | 79,072 |

We selected **32 workers per case**, the fastest tested choice. This does not
establish an optimum above 32 or the best core-efficiency choice. The timings
cover the native transport interval, not the whole campaign preparation and
analysis time. Short runs and the first parameter may not represent other cases.

The log and detailed directories are:

```text
/scratch/project_2020793/tempo_xrf/benchmark-2980467.log
/scratch/project_2020793/tempo_xrf/benchmark-2980467/workers-32-repeat-1/
```

## 14. Why a separate Roihu campaign launcher was needed

The original [campaign script](../Campaign/old_run_cluster.py) hardcoded
`/srv/cluster/TEMPO_XRF_REPO` and management-cluster resource assumptions. The
existing cluster controller also used management-specific scheduler behavior.
It was not launched unchanged on Roihu.

The deployment added:

| File | Purpose |
| --- | --- |
| [roihu_smoke.py](../cluster_jobs/roihu_smoke.py) | Existing campaign factories, isolated smoke preparation and transport checks |
| [roihu_smoke.sbatch](../cluster_jobs/roihu_smoke.sbatch) | Two-worker smoke allocation |
| [roihu_benchmark.sbatch](../cluster_jobs/roihu_benchmark.sbatch) | Bounded worker-count trials |
| [roihu_benchmark_report.py](../cluster_jobs/roihu_benchmark_report.py) | Compact benchmark summary |
| [roihu_campaign.py](../cluster_jobs/roihu_campaign.py) | Frozen parameter selection, case-per-task execution, resume and reporting |
| [test_roihu_campaign.py](../tests/test_roihu_campaign.py) | Eight offline regression checks |

The new runner reuses the original material, tube and detector factory
definitions without executing the old top-level campaign loop. It preserves
the world/geometry/physics defaults and the original total-spectrum uncertainty
criterion. Management source and runtime behavior were not replaced.

Production semantics:

- Exactly the **first 850 CSV data records**, corresponding to simulation IDs
  **0 through 849** in this dataset. The header is not a parameter row.
- **250M primaries per batch**, up to a hard **3B primaries per case**.
- Stop early when total-spectrum relative SE is at most **0.4%**, over
  0–81.92 keV with 8,192 channels of width 0.01 keV.
- One case per array task; at most four cases concurrently, 32 workers each.
- A fresh one-event preflight before production; those events are not pooled.
- Distinct production batch seeds, isolated directories and hashed success
  records. Incomplete attempts are preserved, not accepted as successful batches.
- Atomic per-case HDF5 publication after ROOT validation and event-ID rebasing.
- `precision_met=False` for a case finishing at its cap without meeting target.

The old management loop's `<=` condition could run one extra batch to **3.25B**.
The Roihu runner enforces the intended **3B** cap. It does not use the separate
5% per-element ROI adaptive-campaign criterion.

The eight offline tests cover row freezing, parameter integrity, seed
independence, statistical pooling, HDF5 offsets and publication, cap flags,
corruption rejection and interrupted-run recovery. They are not a full live
validation of all 850 parameter configurations.

## 15. Freeze the production campaign and run the first-case pilot

**Run on Roihu once for a new campaign directory:**

```bash
module load python-data/3.12-14.10
export TEMPO_XRF_REPO=/projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
export TEMPO_XRF_GEANT4_SETUP=/projappl/project_2020793/tempo_xrf/software/geant4-11.4.2/bin/geant4.sh
source "$TEMPO_XRF_GEANT4_SETUP"
source "$TEMPO_XRF_REPO/.venv_roihu/bin/activate"
export PYTHONPATH="$TEMPO_XRF_REPO${PYTHONPATH:+:$PYTHONPATH}"
export MPLBACKEND=Agg

python "$TEMPO_XRF_REPO/cluster_jobs/roihu_campaign.py" prepare \
  --campaign-dir /scratch/project_2020793/tempo_xrf/campaign_first850 \
  --count 850 --workers 32 --concurrency 4
```

The command reported **PREPARED 850 cases; no jobs submitted**. It froze the
CSV selection, implementation hashes, package versions, simulator binary and
Geant4 processes library, and generated `plan.json`, `inputs.csv`, output
directories and `run.sbatch`. Preparation refuses an existing destination;
resume uses the existing plan instead of rerunning `prepare`.

The first-case pilot used the full production stopping policy:

```bash
sbatch --test-only --array=0%1 /scratch/project_2020793/tempo_xrf/campaign_first850/run.sbatch &&
sbatch --array=0%1 /scratch/project_2020793/tempo_xrf/campaign_first850/run.sbatch
```

`--test-only` checked scheduling but did not run a simulation. Its displayed
2980673 was a scheduler estimate, not the actual pilot submission. The submitted
pilot was **2980674**, task **2980674_0**.

It completed in **19 minutes 41 seconds**, exit `0:0`:

| Total primaries | Spectrum relative SE | Target met? |
| --- | ---: | --- |
| 250M | 0.422055% | No |
| 500M | 0.30028% | Yes |

The final log reported:

```text
CASE COMPLETE: row=0; precision_met=True; /scratch/project_2020793/tempo_xrf/campaign_first850/results/row_000000.h5
```

That result was preserved; subsequent submissions excluded index 0.

## 16. Understand the biasing warnings

During the pilot, the Geant4 batch log contained:

```text
G4Exception : BIAS.GEN.06
G4BOptnForceFreeFlight::ApplyFinalStateBiasing(...)
Cumulated weight is null !
This is just a warning message.
```

This is different from the null-pointer segmentation fault. The
[Geant4 free-flight implementation](https://raw.githubusercontent.com/Geant4/geant4/v11.4.2/source/processes/biasing/generic/src/G4BOptnForceFreeFlight.cc)
issues it when the accumulated free-flight weight is at or below `DBL_MIN`.
It did not abort this pilot, which subsequently completed and passed its
numerical stopping criterion.

Related warnings and limitations were already documented in the
[management validation record](GEANT4_REVIEW.md#geometrymaterialsource-coverage).
Their occurrence is not proof of an invalid result, but the passing pilot is
also not proof that all biasing effects are harmless. Warnings were not
suppressed, and the physics settings were not changed to conceal them.

## 17. Discover the submission limit and submit the first wave

The first attempt to submit remaining indices `1-849%4` failed with
`AssocMaxSubmitJobLimit` during `--test-only`. The `&&` prevented the real
submission. No 849-task array was started.

We checked the account's limits:

```bash
sacctmgr show assoc where user=guptaaks account=project_2020793 format=User,Account,Partition,MaxSubmitJobs,MaxJobs,QOS
squeue -u guptaaks
```

For this account in `small`, the observed values were:

| Limit | Observed value | Meaning |
| --- | ---: | --- |
| `MaxSubmitJobs` | 200 | Maximum pending plus running tasks in that association |
| `MaxJobs` | 100 | Maximum running tasks in that association |
| Our array throttle | 4 | Our deliberate maximum simultaneous cases |

Each array element counts as a job for submission limits. `%4` does not make
849 submitted tasks count as four. See [CSC's accounting/QOS troubleshooting](https://docs.csc.fi/support/faq/why-does-my-batch-job-fail/#job-violates-accountingqos-policy).

With an empty queue, we submitted the first 200 remaining indices:

```bash
sbatch --test-only --array=1-200%4 /scratch/project_2020793/tempo_xrf/campaign_first850/run.sbatch &&
sbatch --array=1-200%4 /scratch/project_2020793/tempo_xrf/campaign_first850/run.sbatch
```

The actual submitted array was **2994127**. The last supplied queue output
showed tasks **1, 2, 3 and 4 RUNNING**, and **5–200 PENDING** with
`JobArrayTaskLimit`. That pending reason is the expected four-task throttle,
not evidence that the scheduler rejected or lost those tasks.

The planned waves are:

| Wave | Array indices | Number of cases | Last confirmed state |
| --- | --- | ---: | --- |
| Pilot | 0 | 1 | Completed successfully |
| 1 | 1–200 | 200 | Submitted as 2994127; four running in last report |
| 2 | 201–400 | 200 | Not reported submitted |
| 3 | 401–600 | 200 | Not reported submitted |
| 4 | 601–800 | 200 | Not reported submitted |
| 5 | 801–849 | 49 | Not reported submitted |

In this workflow, wait for the previous wave to finish before submitting the
next full wave. Dependent pending arrays still count toward submission limits;
queuing all waves with dependencies does not solve the 200-task limit. Do not
submit overlapping waves just to refill slots: separate `%4` arrays could then
run more than four cases combined. No automatic wave-submission daemon was set
up, so future waves require deliberate submission.

## 18. Check queue state, actual simulation progress and completion

### Scheduler state

```bash
squeue -j 2994127
sacct --starttime=2026-11-11 -j 2994127 --format=JobID,State,ExitCode,Elapsed
```

`R` means running, `PD` means pending. A `0:0` exit field while a job is still
running is not a completion result. `squeue` lists active jobs; an old job can
disappear and produce `Invalid job id specified` after leaving the active
queue. Use `sacct`, including a start date covering the submission, to learn
whether it completed, failed, timed out or was cancelled.

For the historical pilot:

```bash
sacct --starttime=2026-11-10 -j 2980674 --format=JobID,State,ExitCode,Elapsed
tail -n 30 /scratch/project_2020793/tempo_xrf/campaign_first850/logs/2980674_0.log
```

For task 1 of the first wave:

```bash
tail -n 30 /scratch/project_2020793/tempo_xrf/campaign_first850/logs/2994127_1.log
```

Substitute the real job/task ID, not the literal placeholder `NUMBER`. That
placeholder caused an earlier `Bad job/step specified: NUMBER` error.

### Batch progress

The main Python log can be quiet while transport runs, because native Geant4
output is redirected to the batch's separate `geant4.log`. For the first wave's
case at index 1:

```bash
cat /scratch/project_2020793/tempo_xrf/campaign_first850/cases/row_000001/batch_*/progress.json
tail -n 12 /scratch/project_2020793/tempo_xrf/campaign_first850/cases/row_000001/batch_*/geant4.log
du -h /scratch/project_2020793/tempo_xrf/campaign_first850/cases/row_000001/batch_*/geant4.log
```

The per-batch `progress.json` contains completed primary-event counts. It is
different from the case-level `cases/row_000001/progress.json`, which is updated
after accepted batches and includes pooled uncertainty. Multiple batch files
can be present; their counters are batch-local, not one global campaign count.

To follow a log interactively, use `tail -f` on its exact path. It keeps waiting
even after the job finishes. **Ctrl+C stops the log viewer, not the submitted
Slurm job.** Large warning logs can obscure progress, so event counters are
often the clearer check. Use `scancel` only when actually intending to stop a job.

### Campaign summary

After loading the same Python environment from section 15, run:

```bash
python "$TEMPO_XRF_REPO/cluster_jobs/roihu_campaign.py" report \
  --campaign-dir /scratch/project_2020793/tempo_xrf/campaign_first850
```

This writes `summary.csv` and `summary.json` and verifies completed HDF5 checksums.
As results accumulate it reads more data; use an appropriately allocated job if
the checksum pass becomes too large for light login-node work.

Distinguish these outcomes:

- **`CASE COMPLETE`, `precision_met=True`:** saved data reached the target.
- **`CASE COMPLETE`, `precision_met=False`:** saved data reached the photon cap,
  not the requested precision.
- **`CONFIGURATION REJECTED`:** a recognized fatal configuration exception;
  a rejected record is written, but there is no successful simulation HDF5.
- **`FAILED`, `TIMEOUT`, traceback, unclassified crash:** investigate before
  counting the case as complete or retrying it.

Even scheduler `COMPLETED 0:0` can describe a cleanly handled configuration
rejection. Confirm the case log and result markers, not just the exit status.

## 19. Output layout, resume and retention

```text
campaign_first850/
  plan.json
  inputs.csv
  run.sbatch
  logs/
    2980674_0.log
    2994127_1.log
    ...
  cases/
    row_000000/
      .lock
      preflight-.../
      batch_00000-.../
        config.json
        run.mac
        geant4.log
        progress.json
        simulation.root
      batch_00000.json
      batch_00001-.../
      batch_00001.json
      progress.json
      success.json
    row_000001/
      ...
  results/
    row_000000.h5
    ...
  summary.csv                  generated by report
  summary.json                 generated by report
```

The final HDF5 uses the original simulation ID under
`simulations/simulation_id_0`, with parameters, compiled configuration, event
arrays, pooled yield/SE, primary count, completion flag and precision status.
Event IDs are offset between production batches. One HDF5 per case avoids
parallel writes to the original shared shard file.

ROOT files, logs and failed attempts are retained; there is no automatic output
deletion. Monitor `csc-workspaces` throughout the campaign. Copy final data to
appropriate durable storage before scratch cleanup.

For an interrupted case, keep the frozen plan and investigate the cause first.
The same array index can be resubmitted under that plan. Accepted batches are
checked and reused; unaccepted partial attempts are not pooled. A verified
completed case is skipped rather than overwritten. Do not modify hashed Python
files, the binary, the Geant4 library or numerical package versions mid-campaign;
changed implementations need a separately prepared campaign.

## 20. Partition meanings

These are resource/time policies, not CPU-speed settings. The documented limits
checked during this setup were:

| Partition | Resource model | Maximum duration per job |
| --- | --- | --- |
| `test` | Small validation allocations; up to 2 CPU nodes | 15 minutes |
| `small` | One node, partial-node allocation allowed; up to 384 CPUs | 72 hours |
| `medium` | Full-node allocations, 1–6 nodes | 36 hours |
| `longrun` | One node; up to 192 CPUs | 10 days |

Source: [CSC partition documentation](https://docs.csc.fi/computing/running/batch-job-partitions/).
The `small` model matches a single 32-worker case. `medium` does not automatically
distribute this program across nodes; it would need a suitable execution layout.
A campaign taking days does not require `longrun` if every individual case fits
the `small` time limit. Also, an account's `MaxJobs=100` is not a reservation of
100 nodes and does not override the array's `%4` throttle.

## 21. Runtime estimates and comparison with management

The production-policy pilot, not the short benchmark, supplied a complete-case
measurement: **500M photons in 1,181 seconds**. A simple scenario calculation is:

```text
campaign time ≈ case count × mean case elapsed time / concurrent cases
```

At four continuously running cases, using the first case's speed:

| Assumed average photon budget per case | Approximate time for 850 |
| --- | ---: |
| 500M | 2.9 days |
| 1B | 5.8 days |
| 3B | 17.4 days |

These are scenarios, not measured 850-case benchmarks or guaranteed bounds.
Different materials, stopping budgets, serial processing, queues and manual
wave gaps change the result. Fast-finishers alone give an optimistic early
sample. Use the running wave's complete case times, actual photon counts,
rejections and cap frequency to refine the estimate.

A read-only management comparison found **848 completed results matching the
first 850 CSV rows**, with **283 and 484** rejected by `em2037`. The CSV matched
the one in the original Roihu transfer archive. The successful local runs
recorded **703.75B primaries**; their manifest span was **6 November 05:13:49 to
10 November 15:59:05, Helsinki time**, about **4 days 11 hours**. That is a
calendar span, not a controlled uninterrupted benchmark; the latest repeated
preflight records for the rejected cases were later, on 11 November.

For the same first parameter's 500M primaries, local batch controllers took
**110.266 + 108.664 = 218.929 seconds**, excluding surrounding Python preparation
and reduction/HDF5 work. They requested 20 nodes and recorded 19 distinct nodes
executing shards, at 75 workers per node. Roihu's **19m41s** was a complete case
using 32 workers on one node. Thus the individual local case was faster with
much more distributed resource; this is not a per-core hardware comparison.

Scaling the historical photon total using the first Roihu case gives roughly
**4.8 days** at four cases simultaneously, before queue delays and wave gaps.
That remains a rough projection: 93 historical local cases reached 3.25B while
the new runner caps at 3B, and other materials need not run at the first case's
speed. No 850-case Roihu completion time had been measured when this guide was
written. The management results and Roihu rerun are separate datasets.

## 22. Historical job ledger and last confirmed state

| Job / attempt | Purpose | Recorded outcome |
| --- | --- | --- |
| 2978097 | Initial Geant4 build/install | Completed, 13m22s, exit 0:0; initially lacked required patch |
| 2978936 | Initial XRF executable build | Completed, 5s, exit 0:0 |
| 2979259 | Initial smoke | Failed; native SIGSEGV |
| 2979323 | Native GDB reproduction | Backtrace identified gamma directional splitting |
| 2979578 | Debug-symbol rebuild/reproduction | Submitted; superseded by patch procedure; final state not supplied |
| 2979639 | Patched Geant4 reinstall and XRF rebuild | Build completion reported; repeated smoke subsequently passed |
| 2980022 | Patched smoke, 1,000 primaries | Completed, 10s, exit 0:0, valid ROOT output |
| 2980467 | Worker benchmark, nine trials | All nine trial success markers and timing table reported |
| 2980673 | Pilot scheduling check | `--test-only` estimate, not a submitted simulation |
| 2980674_0 | First production-policy case | Completed, 19m41s, 500M primaries, target met |
| Array 1–849 attempt | Full remaining-array scheduling check | Rejected by 200-task submission limit; no real array submitted |
| 2994127 | First production wave, indices 1–200 | Last report: four running, 196 pending; completion not yet confirmed |

The unpatched diagnostic job requested `RelWithDebInfo` during troubleshooting;
the final patch rebuild inherited its build-tree cache. The final Geant4 build
type was not separately pasted. If needed, inspect it without reconfiguring:

```bash
grep '^CMAKE_BUILD_TYPE:' /scratch/project_2020793/tempo_xrf/build/geant4-build/CMakeCache.txt
```

At the last reported checkpoint, only the pilot was confirmed complete on
Roihu, the first 200-case wave was active, and the other **649 cases had not
been reported submitted**. Do not read this static document as a live status
dashboard. Use section 18 for current state.

## Related documentation

- [Roihu campaign operations](roihu_campaign.md)
- [Management cluster context](CLUSTER_CONTEXT.md)
- [Geant4 validation and known biasing limitations](GEANT4_REVIEW.md)
- [Original end-to-end Python example](../example.py)
