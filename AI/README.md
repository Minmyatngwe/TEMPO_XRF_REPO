# XRF composition transformer

This project lives in `/srv/cluster/TEMPO_XRF_REPO/AI`. It learns elemental mass
fractions from a spectrum and independently known instrument settings. Source
code and preparation stay on management; PyTorch training runs on the reserved
V100 through the existing SSH relay.

This is a research model implementation. A passing software test or a fit to
clean simulations does not establish accuracy on measured specimens. No real
reference measurements have been provided or used to validate this project.

## Model

The default architecture has a 1D convolutional stem, 16-channel patches,
physical energy encoding, numeric settings with missing indicators, material
embeddings, six transformer encoder blocks of width 192 with six attention
heads, and separate composition and presence heads. Mass fractions sum to one
over the checkpoint's element vocabulary. This does not prove that an unknown
sample contains no elements outside that vocabulary.

The numeric and material input allowlists are in `xrf_ai/schema.py`. They exclude
sample composition, sample density, the calculated sample thickness, all
`thickness_limiting_*` diagnostics, simulation IDs, photon budgets and filenames.
Scaling and material vocabularies are fitted only on training records.

The initial default energy grid is 0–160 keV in 4,096 bins (39.0625 eV/bin).
Rebinning integrates overlapping bins rather than interpolating count heights.
It assumes uniform intensity within each original bin; it cannot restore lost
instrument resolution. Coverage is explicit, and cropped count fractions are
reported. Narrower or finer grids can be chosen at preparation, then remain
fixed in the checkpoint. Channel count must be divisible by the patch size.

Training combines absolute fraction loss, a weighted log-fraction loss and
presence loss. Presence probabilities are uncalibrated diagnostics, not physical
detection limits. Models trained with different seeds can be used as an ensemble.
Optional intervals use per-element absolute residuals on the reserved calibration
groups, taking the maximum score across variants of each composition. They
require exchangeability of groups and do not provide simultaneous joint coverage
over all elements. Synthetic calibration does not establish experimental coverage.

## Environments

No installation is required for the currently verified machines:

- Management preparation: `../.venv/bin/python` (NumPy and h5py; no PyTorch).
- GPU training: `python3` (PyTorch 2.7.1+cu118 and NumPy; no h5py).

Run preparation commands below from this `AI` directory. The package is imported
directly from the working directory. Do not install packages or change the
simulation environment on the offline management host.

## Training data

Every dataset is a compressed `.npz` readable without pickle. It contains spectra,
coverage, energy edges, canonical element targets, allowed metadata, provenance
and frozen train/validation/calibration/test assignments. Exact canonical
compositions are grouped before detector variants are split; a parent specimen
cannot have conflicting labels. Near-duplicate compositions still require review.
Preparation refuses overwriting an existing output.

`prepare-clean` reads completed clean simulation groups and reduces weighted
events by each case's actual primary count. It retains total-yield Monte Carlo
uncertainty in audit metadata; it does not invent independent Poisson error bars
from weighted descendants. Source input hashes and file size/timestamp snapshots
are retained. Entire raw source files are not checksummed by this importer.

```bash
../.venv/bin/python -m xrf_ai prepare-clean \
  --input-dir ../Campaign/simulation_clean_fixed_density \
  --output data/clean_pilot.npz --limit 64
```

Use closed, finalized source files. Normal HDF5 locking remains enabled. Cases
with incomplete metadata, invalid events or zero signal are refused rather than
silently dropping their labels. Clean yields have kind `clean_yield`; they are
not detector acquisitions. Training them requires `--allow-clean`, and measured
spectrum prediction from such a checkpoint is refused by default.

For a measured-spectrum model, first produce completed detector-response spectra
using the existing `Campaign/add_noise_sim.py` pipeline, then import its manifest:

```bash
../.venv/bin/python -m xrf_ai prepare-noisy \
  --manifest ../Campaign/simulation_noisy/noise/noise_manifest.csv \
  --output data/detector_counts.npz
```

The manifest describes work; it is not proof that the noisy HDF5 outputs exist.
Missing, incomplete or unfinalized noise outputs are refused. This importer
requires the current bridge schema (`spectrum_counts`, `energy_kev`, completed
flags and clean HDF5 references). It preserves noise seeds and source references.

Real reference acquisitions can be imported with `prepare-manifest`. Use a CSV
with these columns:

| Column | Meaning |
| --- | --- |
| `specimen_id` | Stable physical specimen identity, shared by repeat acquisitions |
| `spectrum_csv` | Path to a spectrum CSV, relative to the manifest or absolute |
| `composition_json` | Ground-truth element-to-mass-fraction JSON mapping, summing to one |
| `metadata_json` | JSON object containing independently known settings |

Spectrum CSV files contain `energy_kev,counts` columns with increasing energy-bin
centers and nonnegative raw counts. Bin edges are inferred from center midpoints.
Calibration coefficients, known resolution and exposure belong in metadata;
unknown composition-dependent quantities do not.

```bash
../.venv/bin/python -m xrf_ai prepare-manifest \
  --manifest references/manifest.csv --output data/references.npz
../.venv/bin/python -m xrf_ai inspect --data data/references.npz
```

At least eight distinct compositions are required. Exact composition groups
receive approximately 70% training, 10% validation, 10% calibration and 10% test.
The split is frozen in the dataset file. Training never reads test or calibration
targets for model selection. Hash checks prevent accidentally evaluating a
checkpoint against a regenerated file with changed split membership.

## Remote GPU workflow

Keep the laptop's existing PowerShell relay open for SSH, transfers and
monitoring. The verified connection is stored outside this project in
`/srv/cluster/.gpu-ssh/config`, alias `xrf-gpu`; credentials are never bundled.

```bash
../.venv/bin/python tools/gpu.py sync
../.venv/bin/python tools/gpu.py push-data data/detector_counts.npz
../.venv/bin/python tools/gpu.py start --name xrf-v1 -- train \
  --data data/detector_counts.npz --config default --device cuda \
  --members 3 --output runs/xrf-v1
../.venv/bin/python tools/gpu.py status --name xrf-v1
```

`sync` uploads only source, configs, documentation and tests to an immutable
content-addressed release under `/home/user/xrf_ai/releases`. `push-data` verifies
the transfer checksum. It reuses identical existing files and refuses to replace
different data under the same name. `start` launches a detached process and
records its actual exit status and logs under `/home/user/xrf_ai/jobs`. Jobs do
not need the laptop connection after launch, but remain subject to the GPU
reservation/container lifetime. `run` instead executes a command synchronously.
Job and run names must be new; checkpoints and existing runs are not overwritten.

Evaluate the selected checkpoints, then calibrate using their reserved subset:

```bash
../.venv/bin/python tools/gpu.py run -- evaluate \
  --data data/detector_counts.npz --checkpoints runs/xrf-v1/member_00.pt \
  runs/xrf-v1/member_01.pt runs/xrf-v1/member_02.pt \
  --output runs/xrf-v1/test_metrics.json
../.venv/bin/python tools/gpu.py run -- calibrate \
  --data data/detector_counts.npz --checkpoints runs/xrf-v1/member_00.pt \
  runs/xrf-v1/member_01.pt runs/xrf-v1/member_02.pt \
  --output runs/xrf-v1/calibration.json
../.venv/bin/python tools/gpu.py fetch \
  --remote runs/xrf-v1 --destination runs/xrf-v1
```

Use exactly the same ordered checkpoints for calibration and prediction. Metrics
include per-element errors and bias, concentration-band errors, mass balance and
uncalibrated presence diagnostics. A checkpoint includes architecture, weights,
metadata encoder, element vocabulary, energy grid, dataset hash, optimizer state,
epoch and seed. It is loaded with `weights_only=True`. Training writes history,
source hashes, environment provenance and `TRAINING_COMPLETE.json` only after all
members finish; interrupted runs may retain a best checkpoint without that marker.

## Prediction

With PyTorch available, use:

```bash
python3 -m xrf_ai predict \
  --checkpoints runs/xrf-v1/member_00.pt runs/xrf-v1/member_01.pt runs/xrf-v1/member_02.pt \
  --spectrum unknown.csv --metadata instrument.json \
  --calibration runs/xrf-v1/calibration.json --output prediction.json
```

For remote prediction, put input files under the remote `data` directory using
`tools/gpu.py push-data`, and execute the same arguments through `tools/gpu.py run`.
Output includes fractions, wt%, presence probabilities, ensemble spread,
optional intervals, checkpoint hashes, cropped counts, missing or out-of-range
settings and unseen materials. Ensemble spread is not a calibrated interval.
Out-of-domain flags are diagnostics, not a guarantee that every unsupported
sample will be detected. All predictions remain explicitly marked as research
outputs pending independent real-specimen validation.

## Reproducible software test

```bash
../.venv/bin/python -m unittest discover -s tests -v
../.venv/bin/python -m xrf_ai demo --output data/demo.npz
../.venv/bin/python tools/gpu.py sync
../.venv/bin/python tools/gpu.py push-data data/demo.npz
../.venv/bin/python tools/gpu.py exec -- python3 -m unittest discover -s tests -v
../.venv/bin/python tools/gpu.py start --name demo-v1 -- train \
  --data data/demo.npz --config smoke --device cuda --output runs/demo-v1
```

The demo has three toy Gaussian peak templates and is for software verification,
not scientific benchmarking. The full default network and 92-element campaign
adapter should also be checked on a bounded clean-data pilot with `--allow-clean`.

## Scientific work remaining

- Produce and validate detector-count training data; the inspected noise output
  directory currently contains a manifest without saved noisy spectra.
- Audit local/Roihu binary and physics differences before pooling their results
  (`../docs/roihu_local_final_merge.md`). A matching parameter JSON is insufficient.
- Expand realistic sample density, thickness and matrix coverage. The current
  local input CSV fixes density at 5 g/cm³ and its smallest nonzero fractions are
  about 0.1 wt%; ppm-level capability is not established.
- Choose a measurable element/material domain and collect independent reference
  specimens for fine-tuning and final evaluation. Full 92-element labels do not
  make every concentration identifiable from every instrument setup.
- Calibrate uncertainty against representative real specimens and assess
  coverage under instrument and material changes.

Implementation references: [PyTorch TransformerEncoder](https://docs.pytorch.org/docs/2.7/generated/torch.nn.TransformerEncoder.html),
[checkpoint serialization](https://docs.pytorch.org/docs/2.7/notes/serialization.html),
and [mixed precision](https://docs.pytorch.org/docs/2.7/amp.html).
