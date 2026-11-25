# Pilot photon budgets

The [adaptive campaign worker](adaptive_campaign.md) now applies this measurement
and top-up procedure separately to each case and stores the actual count and
quality flags in HDF5 and CSV.

For estimates directly from `config.json`, without running a pilot, see the
[calibrated photon-budget estimator](photon_budgets.md). It returns explicit
unknown results where its current calibration is insufficient.

`cluster_jobs/pilot_run.py` runs a small quantitative Geant4 batch and estimates
the total primary photons needed for a chosen Monte Carlo precision. It accepts
an existing **compiled** directory containing matching `config.json` and
`run.mac`. Recompile after changing tube voltage, filters, geometry or sample;
editing only the JSON can leave the source spectrum inconsistent.

The command uses the existing Slurm runner and `geant4_code/build/sim`. Each
shard sources the shared Geant4 environment. Use the working management venv;
no installation or Internet access is needed. The default allocation is one
discovered node, 80 workers, and one chunk. The 80-worker default follows the
recorded full-XRF benchmark; use `--workers 40` or explicit `--nodes` when needed.

## First test

From `/srv/cluster/TEMPO_XRF_REPO`, prepare without submitting anything:

```bash
.venv/bin/python cluster_jobs/pilot_run.py Campaign/test --prepare-only
```

Run one five-million-primary pilot:

```bash
.venv/bin/python cluster_jobs/pilot_run.py Campaign/test \
  --events 5000000 --target-rse 0.05
```

Use an immutable completed cluster-run directory instead of `Campaign/test` if
another campaign is actively replacing that directory's compiled inputs. The
pilot copies its inputs into a new directory before submitting.

The preflight prints `GEOMETRY WARNING` when the source-to-sample centre line
crosses the detector housing's outer box. It records this in
`pilot_plan.json.geometry_check` and in the report's embedded plan. Check the
actual geometry before spending a large photon budget on such a case. This is a
conservative envelope test for `face_sample` detector placements, not a complete
finite-beam obstruction check; `clear_centre_line` does not establish that the
entire beam clears the housing. Unsupported placements are `not_checked`.

The command prints the report/plot paths and, for each energy window, its Monte
Carlo error, contributing primary count and estimated total required photons.
It stops after this batch by default, even if the estimate is very large.
`--max-events` is the projection cap in this mode, not an instruction to run it.

The default output is `<config_dir>/pilot_runs/<UTC timestamp>_<id>/`:

- `pilot_plan.json`, `config.json`, `run.mac`: input snapshot and settings.
- `pilot_report.json`: actual total primaries, ROI yields/errors, projections,
  batch job IDs, source paths and stopping reason.
- `pilot_spectrum.png`, `spectrum.csv`: raw detector response before noise.
- `pilot_tallies.npz`: pooled primary count, signed ROI moment sums, positive
  signal/background sums and weighted histogram. These are sufficient to
  reproduce the reported uncertainties for these exact windows.
- `cluster_runs/`: immutable batch outputs and success-marked ROOT shards.

`--output-dir Campaign/my_pilot` selects another **new** directory. Existing
directories are refused. Pilot runs use `publish=False`; they do not replace
the frontend's `simulation.root`, modify manifest `beam_on`, or finalize campaign
HDF5 shards.

## Choose the peaks

With no explicit ROIs, xraylib supplies one alpha-line energy for every sample
element: K-alpha if its K edge is below the source maximum, otherwise L-alpha,
otherwise M-alpha. The source maximum is read from positive GPS histogram
weights in the macro. Automatic selection requires an elemental Geant4 sample
or explicit custom-material compositions. Elements with no usable line are
listed in `skipped_elements`; the report covers only the selected windows.

The default signal window is line energy +/- 0.15 keV. Adjacent sidebands are
used for a local continuum estimate. Review these windows in the plot, especially
for low-energy, overlapping or closely spaced lines. You can choose exact windows:

```bash
.venv/bin/python cluster_jobs/pilot_run.py Campaign/test \
  --roi Fe_Kalpha:6.25:6.55 --roi Cu_Kalpha:7.9:8.2
```

Explicit windows also receive nearby sidebands. These are **local ROI
statistics**, not a fitted, provenance-tagged estimate of a particular element's
fluorescence. A neighbouring line or housing fluorescence can contaminate the
signal or sidebands. Automatic selection does not establish that an element is
physically detectable, and inaccessible K lines do not imply absence of L lines.

## Additional batches

Enable bounded automatic top-ups explicitly:

```bash
.venv/bin/python cluster_jobs/pilot_run.py Campaign/test \
  --events 5000000 --target-rse 0.05 \
  --adaptive --max-events 150000000 --max-batches 8
```

The runner stops when all selected ROIs meet the target, the total photon budget
is reached, or the batch limit is reached. `stop_reason` distinguishes these
outcomes. Batches use different recorded seed pairs and identical input snapshots.
The minimum is 30 signal-contributing **primaries**, configurable with
`--min-signal-events`; split descendants do not count as independent histories.
Unresolved windows trigger exploratory batches rather than an infinite estimate.
The adaptive mode is a bounded precision heuristic; it is not a rigorous
sequential confidence-interval procedure. Check sensitive decisions with an
independent fixed-size run.

For event i and window j, the score is total signal weight minus total sideband
weight times the signal/sideband width ratio. The reducer groups **all** rows for
each primary before squaring this signed score. Missing primaries contribute
zero and remain in the denominator. This preserves splitting correlations and
signal/background covariance. Independent batches pool primary counts and raw
first/second moments; their standard errors are not averaged.

For positive, sufficiently sampled net yield, the projection is
`N_required = N_current * (current_RSE / target_RSE)^2`, rounded up and never below
the actual total. Zero detections, nonpositive background-subtracted yields, and
too few contributing histories remain `unresolved`. The projection can exceed
the configured cap, and is not a promise that spending that budget will succeed.

More Geant4 photons reduce numerical uncertainty. Physical current, acquisition
time, resolution and pulse processing still determine the final measurement's
visibility. The pilot does not run the detector-noise pipeline or change exposure.

## Choose which elements control stopping

The default remains `--stop-on all`. To require convergence only for elements
whose whole-sample mass fraction is at least 1 wt%, use:

```bash
.venv/bin/python cluster_jobs/pilot_run.py Campaign/pilot_clear_beam \
  --events 5000000 --adaptive --max-events 150000000 --stop-on major
```

`--major-min-fraction` changes the threshold (default `.01`). Automatic
elemental ROIs are required in this mode. Every selected element remains in the
report, including all traces. Each region has `required_for_convergence`; the
report lists `required_regions`, `precision_scope`, and
`all_regions_precision_met`. A `precision_met` status for required regions does
not claim that monitored traces passed. This explicit policy prevents one weak
trace from automatically controlling the budget for every major peak. It does
not establish that the trace is physically undetectable.

Net signal consistent with zero to floating-point roundoff after sideband
subtraction is treated as zero/unresolved, rather than producing an enormous
relative error from numerical cancellation.

## A small study across existing sampled inputs

`cluster_jobs/pilot_campaign.py` maps existing exported campaign rows to isolated
compiled inputs, screens the primary centre line against the detector housing,
and selects a voltage/distance coverage subset. It preserves sampled values and
saves exclusion reasons in `candidate_screening.json`. It does not modify the
source Parquet file or the production campaign runner.

For example, prepare six cases with an overall ceiling of 150 million primaries:

```bash
.venv/bin/python cluster_jobs/pilot_campaign.py \
  --manifest Campaign/sampled_small_test.parquet \
  --base-config Campaign/pilot_clear_beam/config.json \
  --study-dir Campaign/pilot_study_6 \
  --cases 6 --events 5000000 --adaptive --max-events 25000000 \
  --stop-on major --nodes node-01-001
```

Preparation submits no jobs. `--study-dir` must be new. Each case starts at five
million events; with six cases and a 25-million per-case maximum, the total is at
most 150 million. The saved plan is immutable with respect to execution options:

```bash
.venv/bin/python cluster_jobs/pilot_campaign.py \
  --study-dir Campaign/pilot_study_6 --run
```

This command uses the saved node, photon limits and stopping policy. Repeating
it skips completed cases after checking their input hashes. Interrupted cases
are refused for inspection instead of starting their budget again silently.
`study_results.json` and `study_results.csv` update after each case. Case folders
retain raw rows, compiled inputs, source metadata, reports, plots and ROOT files.

The campaign policy is **retain weak cases with quality flags**. Every executed
case stays in the study, including those that exhaust their photon cap. Summary
flags distinguish `mc_budget_exhausted`, `required_precision_not_met`,
`required_regions_unresolved` and `monitored_regions_not_at_target`. Geant4
`GeomVol1002` overlap warnings are counted separately and flagged for geometry
review. These flags do not establish physical nondetection:
`physical_detectability` remains `not_evaluated` until exposure and detector
response are specified. Candidate geometry exclusions are saved separately;
they do not remove rows from the original manifest.

The study uses the currently exported schema from `sampling_geometry.py`:
explicit focal/window sample distances, window-relative collimator gap and
`*_elevation_deg` passed unchanged to the actual Geant4 coordinate convention
(polar from +Y, azimuth in XZ). It does not use the older sampler's cached
polar-from-+Z vectors. It uses each saved whole-sample density and composition,
including for pure samples. Where absent from the export, the established sample
dimensions are 3-mm radius or 6-by-6-mm box, and housing clearance/walls are
2/.25/.25 mm. Detector filters are not supported by this builder and are refused
if present rather than ignored.

This is a subset of existing samples, not a fresh full-range LHS design. The
current small manifest keeps detector dimensions and housing materials fixed;
it does not yet cover every range in the proposed full campaign. Centre-line
screening also does not replace full beam/solid-overlap checks. Use the study to
measure which actual cases converge cheaply and which exhaust their cap.

## Analyse an existing completed run

This submits no jobs:

```bash
.venv/bin/python cluster_jobs/pilot_run.py \
  Campaign/test/cluster_runs/<completed-run> --analyze-only
```

The primary denominator comes from the completed controller and merger metadata,
not the number of ROOT rows. Failed or partially merged runs are refused.

## Validation

```bash
MPLCONFIGDIR=/tmp/tempo-pilot-matplotlib \
  .venv/bin/python -m unittest -v tests.test_pilot_run tests.test_pilot_campaign
```

Tests exercise correlated weighted histories across ROOT read chunks, signed
background subtraction, empty output, sparse splitting, unequal batch pooling,
budget projections, invalid inputs, non-publishing preparation, partial-run
rejection and adaptive seed/count accounting.

Management validation on 2026-10-29: all 10 focused tests passed. Slurm job 14698
then ran 5,000,000 primaries on `node-01-001` with 80 workers in 12.17 seconds of
Geant4 time. Inputs were the immutable Au/Cd/Pd/Sn configuration from
`Campaign/test/cluster_runs/20261029_150629_71e3ddad` (38.13 kV; Cd about 151 ppm).
Results are in `Campaign/pilot_test_5m/`. The four windows had 2/1/4/15
signal-contributing primaries, so every photon projection correctly remained
unresolved. Analysis of that configuration's existing completed 150-million
run, saved in `Campaign/pilot_reference_150m/`, produced 47/36/119/461 contributing
primaries and relative net-ROI errors of 84.3%/64.5%/27.3%/44.6%. These large,
weight-sensitive errors make its multi-billion-photon projections preliminary.
The analysis-only check used no additional Geant4 jobs. Both tests preserved
the existing compiled inputs and published ROOT results.

### Geometry diagnosis and controlled comparison, 2026-10-30

The original configuration puts the tube and detector directions just 10.32
degrees apart. Intersections with the saved Geant4 polyhedron mesh confirmed
that its central primary ray crosses both nickel housing layers before reaching
the sample. This is beam shadowing despite the absence of solid overlap errors.
The ROI data contain large full-weight continuum contributions relative to the
sample's split detections; Cd's 24 signal-window rows all had weight one. Energy
alone does not establish their creator process or material of origin.

A diagnostic copy in `Campaign/pilot_clear_beam/` changes only
`detector.placement.position.elevation_deg` from 142.2133 to 45 degrees. Tube,
sample, distance, housing and source-spectrum inputs are identical. This changes
the physical measurement geometry; its yields must not be substituted for the
original obstructed configuration.

Slurm job 31244 used the same five-million-primary count and seed base 891234
as the original standalone pilot. The clear-beam comparison reached relative
net-ROI standard errors of 2.82% for Au, 2.45% for Pd and 1.81% for Sn, from
1,282/1,758/3,112 signal-contributing primaries. Cd remained unresolved with 22
contributing primaries and a nonpositive background-subtracted estimate. Its
roughly 151-ppm concentration remains part of the saved input and the report;
passing the three larger peaks does not establish trace precision.

Reports and raw data are in `Campaign/pilot_clear_beam_test_5m/`; the comparison
plot and diagnostic summary are in `Campaign/pilot_geometry_diagnosis/`.
All 13 focused tests passed, including intersecting and clear positions and
unsupported orientations. Campaign design should screen the full beam and
intended sample illumination before photon-budget selection. Preserve
intentionally shadowed or weak-trace cases with their quality flags rather than
silently changing their sampled parameters or calling them converged.

### Six-case study, 2026-10-30

`Campaign/pilot_study_6` selected six existing rows from 183 centre-line-clear
candidates in the 221-row small manifest; 38 housing-path exclusions were
recorded. Selected inputs span 20.69--70.00 kV and 15.97--147.90 mm focal-to-sample
distance. The saved study uses `--stop-on major`, initial 5M batches and a 25M
per-case cap. It completed 23 Slurm batches and exactly 150M primaries total.

All six cases reached their caps and were retained with quality flags, as
requested. Seven of 21 required ROIs met the 5% standard-error target; no case
met it for every required ROI. No `GeomVol1002` overlap warning was found in
the saved logs; this does not validate full finite-beam clearance. Summary CSV,
JSON, per-case reports and raw data are preserved. `validation_summary.json`
records counts. Rerunning the saved study command refreshed summaries by reading
completed cases without submitting further jobs. All 21 focused tests passed,
including raw input mapping, source units/distance, stopping scope, numerical
background cancellation, weak-case retention and resumption without resubmission.
