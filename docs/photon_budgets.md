# Photon counts from simulation inputs

For **automatic measured budgets during every campaign simulation**, use
[`run_worker.py --adaptive`](adaptive_campaign.md). The standalone learned model
described below remains an input-only estimate with limited calibration coverage.

`cluster_jobs/photon_budget.py predict` estimates the required Geant4 primary
count from a `config.json`. It generates the source spectrum from those inputs;
it does not run a pilot or Geant4. Geometry, source spectrum, sample composition,
attenuation and detector acceptance all affect the estimate.

This is a first calibrated model with explicit abstentions. It does not cover
every combination in the proposed random-material campaign. A numeric result is
an estimate for the stated Monte Carlo precision, not a guarantee that a physical
measurement will show every element.

## Query the calibrated model

From `/srv/cluster/TEMPO_XRF_REPO`:

```bash
.venv/bin/python cluster_jobs/photon_budget.py predict \
  Campaign/pilot_clear_beam/config.json \
  --model Campaign/photon_budget_calibration/model_v4.json \
  --target-rse 0.05 --max-events 150000000
```

The clear-beam example returns:

```json
{
  "status": "estimated",
  "estimated_photons": 1670279,
  "recommended_photons": 23800000
}
```

`estimated_photons` is the central prediction. `recommended_photons` adds the
empirically calibrated upper margin, then rounds up to 100,000 photons, with a
100,000-photon minimum. The large margin reflects the remaining variability
between cases; it is not a claim that the central estimate is exact.

The full result includes required and monitored lines, quality reasons and
held-out validation statistics. `--output path.json` saves it. Use the
recommendation as the event count for a matching compiled simulation; recompile
the source macro after changing inputs.

To check a recommendation and allow bounded top-ups if it underpredicts, the
existing runner accepts that count as its first batch:

```bash
.venv/bin/python cluster_jobs/pilot_run.py Campaign/pilot_clear_beam \
  --events 23800000 --target-rse 0.05 --stop-on major \
  --adaptive --max-events 150000000
```

There are three outcomes:

| Status | Meaning |
| --- | --- |
| `estimated` | A numeric recommendation fits within `--max-events`. |
| `above_budget` | An estimate is supported, but its upper recommendation exceeds the limit. The actual count remains in `uncapped_recommended_photons`; it is never replaced by the cap. |
| `unknown` | Evidence or input support is insufficient. Photon counts are null and reasons are supplied. |

An unknown case needs a measurement-based [pilot](pilot_runs.md) to choose its
budget. A suspected obstruction needs geometry review. Weak cases and their
composition labels remain available with quality flags when a photon cap is
reached.

## What the count means

The target is **5% relative Monte Carlo standard error in each required net
energy ROI**, using the automatic K/L/M-alpha windows and adjacent sidebands
documented in the pilot guide. Required elements have at least 1 wt% of the
whole sample. Traces remain monitored and do not control the recommendation.
These are local energy-window scores; overlapping lines or housing fluorescence
can contribute. This is not an element-specific spectral fit.

Scores are grouped by primary event before squaring. Split descendants remain
correlated, and primaries without detector rows remain in the denominator.
Reference labels use
`N_required = N_reference * (RSE_reference / 0.05)^2`, without clamping them to the
reference run size. A label needs a positive net yield, at least 100 contributing
primaries, and reference RSE at most 20%. Other labels remain unknown rather than
becoming an arbitrary 25M/150M target.

Current, live time, FWHM and pulse processing belong to the later detector-noise
stage. `physical_detectability` remains `not_evaluated`.

## Calibration and limitations

The frozen dataset is
`Campaign/photon_budget_calibration/combined_observations.json`: 295 unique
historical configurations plus 24 new detector configurations. Repeated physical
inputs are grouped; the largest completed reference is retained instead of
pooling potentially repeated seeds. Only cleanly completed, merged runs enter
the dataset.

The new detector sweep used 5M photons per case, 120M total. It covers radius
2–10 mm, thickness 0.5–5 mm on a logarithmic scale, feasible aperture radii
1–9 mm and sample distance 17–35 mm. Source and sample are fixed to the
clear-beam Au/Sn/Pd/Cd example. Outer and inner housing materials vary together
over Ni, Al, Cu and W. This does not validate independent combinations of all
materials and dimensions. Two explicit detector endpoints are reserved for
training.

The model uses a front-surface slab fluorescence/attenuation calculation as a
feature, then learns corrections to the required variance coefficient with
nearest neighbours in scaled feature space. The slab feature is not used as an
absolute XRF prediction. Configuration groups are split before label filtering
or scaling: 191 training, 64 calibration and 64 test groups.

An empirical one-sided upper-error quantile supplies the nominal 90% upper
prediction bound. The legacy field `prediction_interval_photons` holds
`[2, upper_bound]`; the lower value is trivial, not a calibrated lower estimate.
Nominal coverage is not a per-case guarantee, and filtering to issued
recommendations does not create a conditional coverage guarantee.

At a 1B-photon reporting limit, the held-out test issued 17 numeric
recommendations out of 64 cases; all 17 had
stable reference labels. Sixteen of those recommendations covered the measured
reference requirement (94.1%). Median central-prediction error was a factor of
1.33. The remaining cases received explicit abstentions or exceeded the numeric
evaluation limit. Reference budgets are themselves variance estimates.

Four affordable held-out configurations were then rerun with fresh seeds at
their recommended counts. All passed the 5% target:

| Slurm job | Recommended photons | Largest required ROI RSE |
| --- | ---: | ---: |
| 31330 | 2,000,000 | 0.88% |
| 31331 | 4,100,000 | 1.13% |
| 31332 | 20,000,000 | 1.32% |
| 31333 | 49,600,000 | 1.22% |

These checks used 75.7M photons total, with zero `GeomVol1002` occurrences in
their logs. They cover one Nb configuration and three detector variants of the
Au/Sn/Pd/Cd example; they do not establish full-campaign coverage. Repeating the
completed saved confirmation plan was also verified to submit no further jobs.
The JSON evidence, CSV and scientific figure are saved as
`Campaign/photon_budget_calibration/validation_summary.json`,
`independent_checks.csv` and `validation_summary.png`. The accompanying
`make_validation_report.py` rebuilds them from the immutable run artifacts.

Abstentions include unsupported orientations, back-side/grazing views, external
filters/masks, unseen material/physics combinations or sample elements,
out-of-range dimensions, distant feature neighbours, unresolved nearby labels,
and possible detector-housing obstruction of the primary centre line. Circular
detectors, circular/rectangular samples, elemental or explicit mixture materials,
and air/vacuum worlds are currently supported. Geometry screening is a
conservative centre-line envelope test, not a full beam or overlap validation.

The model records the actual simulation-binary hash and relevant Python-code
hashes. Prediction abstains and independent validation refuses to run after
those implementations change. Recalibrate for a changed binary, scoring rule,
source implementation or feature calculation.

## Reproduce or extend

Read existing responses without submitting jobs:

```bash
.venv/bin/python cluster_jobs/photon_budget.py collect \
  --runs Campaign/test/cluster_runs --output-dir Campaign/new_budget_observations
```

Train from an observation JSON in a new model file:

```bash
.venv/bin/python cluster_jobs/photon_budget.py train \
  --observations Campaign/photon_budget_calibration/combined_observations.json \
  --model Campaign/new_model.json
```

Training saves the model, feature/provenance records and a separate held-out
validation report. Unknown labels remain available to the abstention classifier.
Housing-obstructed configurations are excluded from numerical fitting and always
abstain. Existing models are not overwritten.

Prepare independent confirmations at held-out recommended counts:

```bash
.venv/bin/python cluster_jobs/photon_budget.py validate \
  --model Campaign/photon_budget_calibration/model_v4.json \
  --output-dir Campaign/new_budget_confirmation \
  --cases 4 --max-total-events 200000000
```

Review `validation_plan.json`, then repeat with `--run`. Saved input/model hashes,
counts, worker/node selection and disjoint seeds define execution. Runs use the
existing Slurm controller with `publish=False`. Results update after each case;
completed recorded cases are skipped on repeat execution. Incomplete case
directories are refused for inspection.

`cluster_jobs/budget_sweep.py` similarly prepares a new detector calibration
sweep and runs its saved plan only with `--run`. It checks input hashes, uses
distinct recorded seeds, runs at most one controller per selected node and
retains all responses. Its default four-node plan has 24 × 5M photons.

Focused checks:

```bash
MPLCONFIGDIR=/tmp/tempo-pilot-matplotlib .venv/bin/python -m unittest -v \
  tests.test_budget_model tests.test_pilot_run tests.test_pilot_campaign
```

All 35 focused tests passed on 2026-10-30. The broader suite ran 68 tests with
two unrelated errors: the frontend stop-test fixture lacks `_tqdm_output`, and
`test_response_pipeline` imports a missing `Campaign_50M/run_worker.py`.
