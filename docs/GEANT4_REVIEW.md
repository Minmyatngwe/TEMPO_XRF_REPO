# Geant4 validation — 2026-10-13

Scope: current Geant4 source and the frontend's `full_xrf_example` configuration.
Sample tilt was excluded. The initial runs were local; a fresh distributed
follow-up is recorded below.
Existing frontend run outputs were preserved; test outputs are under
`/tmp/tempo-geant4-review/validation` (temporary, not an archived dataset).

## Changes

- GPS defaults to gamma; macros can still set the particle and energy spectrum.
- No-macro runs explicitly warn that they use the GPS default energy, not the
  configured X-ray tube spectrum.
- Internal masks without housing fail rather than silently disappearing, matching
  the Python API's requirement that internal masks belong inside housing.
- External detector filters/collimators retain gaps measured from the active
  detector surface. Gaps must clear the housing and window. For the example this
  minimum is 2 + 1 + 1 + 0.01 = 4.01 mm. Components intended inside the housing
  should be configured as internal masks.
- Zero-deposit steps do not alter detector hit weights. A root's weight is taken
  from the pre-step point of its first positive deposit.
  With constant weights inside the detector, this gives the same scoring result
  as the original assignment on every step; it is not a biasing correction.
- Virtual collimator area is calculated during geometry construction, avoiding
  concurrent writes by primary-generator worker constructors.
- Misleading initialization/debug messages were removed.
- The unimplemented RoboAI fluorescence dataset fails explicitly; ANSTO and
  Bearden remain available.

## Checks and results

Geant4 11.4.2 builds passed, including `geant4_code/build/sim`, the executable
referenced by `cluster_jobs/run_shard.sbatch`.

The example's 50 kV macro was shortened to 200,000 events, with seeds 12345 and
67890. Its `/gps/particle gamma` command was removed to exercise the C++ default.

| Run | Threads | Recorded hits | Weighted hits | Fe K-alpha window | Fe K-beta window |
| --- | ---: | ---: | ---: | ---: | ---: |
| Interaction biasing and splitting | 2 | 1307 | 95.0736 | 78.5390 | 10.5696 |
| Both disabled | 2 | 92 | 92 | 72 | 13 |
| Interaction biasing and splitting | 1 | 1307 | 95.0736 | 78.5390 | 10.5696 |

Peak windows were 6.3–6.5 keV and 6.95–7.15 keV. The biased and unbiased totals
differ by approximately 0.31 of the unbiased Poisson standard deviation. This is
a consistency check, not a precise validation of biasing uncertainty: split
histories can be correlated.

ROOT inspection confirmed finite positive energies/weights, unique
`(EventId, rootId)` rows, and agreement between histogram totals and ntuple
weights. One- and two-thread weighted results agreed to floating-point precision.
The unbiased weights were all one. ROOT reads used uproot's explicit
`MultithreadedFileSource`; its default file reader stalled in this environment.

Additional checks:

- No macro: exit zero, exported primary tracks are gamma.
- Masks without housing: rejected with `MasksRequireHousing`.
- External filter with 0.1 mm gap inside example housing: rejected with
  `InvalidExternalGap`, specifying the required 4.01 mm minimum.
- External filter with 4.1 mm gap: completes 1000 events without overlap warnings.
- RoboAI dataset: rejected with `UnsupportedFluDataset`.
- The valid configurations tested above produced no Geant4 exception or overlap
  warnings; this does not establish that every possible configuration is valid.

## Remaining limits

- Absolute flux and detector response are not calibrated against experimental
  measurements. Software checks for flux scaling, noise, frontend integration,
  and saved distributed results are described below.
- Interaction biasing is attached only to the sample, and splitting is activated
  only in SampleRegion. For detector histories whose contributing tracks retain
  the same weight, the existing root-based scoring is consistent with this setup.
  Contributions with different weights within one root (for example, a track
  returning after a biased sample interaction) would need a separate scoring
  design review; keeping the first weight does not solve that case.
- The histogram is fixed at 0–100 keV. Higher-energy configurations need a wider
  histogram; the ntuple still records deposited energies outside that range.
- Browser exports still use paths relative to the process working directory.
- Sample tilt remains outside this review.

## Follow-up: flux, noise, frontend and cluster checks

### Corrections

- ROOT readers in detector-noise reduction, shard merging, and the campaign worker
  explicitly use uproot's local `MultithreadedFileSource`. This avoids the default
  reader stall observed here. This handler is documented by
  [uproot](https://uproot.readthedocs.io/en/latest/uproot.source.file.MultithreadedFileSource.html).
- The older `apply_pileup()` helper now flushes its final pending pulse, including
  when it spans chunks. The main streaming noise pipeline already flushed it.
- The noise pipeline returns channel centers rather than lower bin edges.
- `last_incident_photons` now describes the requested acquisition live time,
  matching `last_mas` and the returned scaled spectrum.
- Custom-source plot titles no longer attempt to format an absent current.
- ROOT reduction checks event ranges, finite energies/weights, nonnegative
  weights, and basic binning/chunk parameters.
- The campaign's preferred `geant4_code/build_cluster/sim` was rebuilt with the
  current Geant4 changes.

### Verification

The regression tests are in `tests/test_response_pipeline.py`. Run with the repo
virtualenv:

```bash
.venv/bin/python tests/test_response_pipeline.py -v
```

The checks cover:

- Event-based weighted channel and spectrum standard errors, including primaries
  with no detections and split detections spanning ROOT read chunks. The campaign
  reducer and detector-noise reducer agree on the same synthetic input.
- Pile-up across chunks with the final pulse retained.
- A 100,000-photon noise sample matching the requested 140 eV FWHM at 5.9 keV.
- Correct channel centers, spectrum scaling and Poisson arrival sampling.
- SpekPy fluence doubles with mAs and quarters when source distance doubles;
  changing mAs leaves source-shape weights unchanged. The source-to-collimator
  distance is 110 mm for the example; radius 0.15 mm becomes 0.015 cm for the
  fluence-area product. SpekPy's [web interface](https://spekpy.smile.ki.se/) identifies
  distance in cm and charge in mAs.
- Frontend configuration export/import, acquisition metadata, and custom-source
  plotting without a current value.

A fresh frontend builder -> compile -> 20,000-event Geant4 run -> detector noise
-> spectrum HTML workflow completed in `/tmp/tempo-geant4-review/frontend-e2e`.
It also produced both browser export files in the launch layout used by shards.

Two isolated local shard-launcher runs of 10,000 events each completed with
distinct seeds. Their merge preserved all 142 ROOT rows and reported 20,000
primaries. These exercised the real shard script and simulator without Slurm.

Saved distributed run `20261013_151052_669dc866` (job 459) was checked read-only:
20 distinct nodes, 100,000,000 primaries, valid success markers and seeds,
correct event offsets, and 682,894 merged rows. The sum of weights was preserved
at 50,111.6546073. A new distributed smoke job was not submitted because job 460
occupied all 20 nodes at the time of inspection. Its existing inputs and outputs
were left untouched.

Python compilation and shard shell syntax checks passed. Detailed temporary
logs are under `/tmp/tempo-geant4-review`.

### Practical limits

- Software consistency does not establish experimental accuracy of absolute tube
  output, detector FWHM parameters, or the simplified pile-up model.
- When `simulation_time_s` differs from `live_time`, the pipeline samples the
  former duration and scales counts to the latter. Those scaled counts may be
  fractional and are an estimate, not a new independent Poisson acquisition at
  the requested live time. Equal durations avoid that distinction.
- Browser exports remain relative to the working directory. The frontend and
  shard launch layouts were checked; arbitrary launch directories still need
  the appropriate export directories.
- Both saved distributed outputs and a fresh distributed run with the latest
  Python changes were verified; see the follow-up below.
- Sample tilt remains excluded.

## Fresh distributed follow-up

After nodes became idle, Slurm job 461 completed on all 20 distinct compute nodes
with the current executable and Python merge code: 1,000 events per node,
40 workers per node, 20,000 primaries total. The test used isolated inputs and
outputs under `/srv/cluster/tempo-validation-20261013` and disabled publication
to the frontend's production result file.

Results:

- All 20 success markers matched the expected events, worker count, nodes and
  distinct seed pairs. Every shard produced both browser export files.
- No shard log contained a Geant4 exception or overlap warning.
- The merged file's 143 rows matched the source shards exactly, column by column,
  including event IDs with their offsets, root IDs, energies and weights.
- Total weighted hits: 10.6388438655; per-primary spectrum yield:
  0.000531942193275, with event-based standard error 0.0000471785310104.
- Detector-noise processing on the merged ROOT file completed. For 1,000,000
  incident photons over one second, the expected detector count was approximately
  532 and the sampled count was 551. The difference is consistent with Poisson
  variation. Channel centers and scaled yields matched their expected values.
- Production results were not replaced.

Machine-readable results and the verification script are saved in
`/srv/cluster/tempo-validation-20261013/validation_result.json` and
`/srv/cluster/tempo-validation-20261013/check_results.py`. Full shard logs and
ROOT outputs are in
`/srv/cluster/tempo-validation-20261013/cluster_runs/20261013_152303_60b183d4_cluster-smoke`.

This closes the outstanding fresh distributed execution check. Experimental
calibration and sample tilt remain outside the validated scope.

## Extended configuration, pile-up and frontend checks

The next checks used isolated artifacts under
`/srv/cluster/tempo-validation-20261013` and preserved production results.

### Frontend

Eight Streamlit AppTest checks passed in `tests/test_frontend_controls.py`:
compile/run gating, starting a run, successful completion with a ROOT file,
failure clearing previous results, refusing success without ROOT, stop-state
cleanup, disabling runs after configuration changes, and Results/noise behavior.
The Results checks also verify the CSV payload and that long acquisitions retain
the default simulation duration.
They use controlled subprocess doubles, not a graphical browser.

Two actual issues were corrected in `components/results_page.py`:

- Custom-source Results no longer crash when `last_mas` is absent; exposure is
  displayed as unavailable.
- Failed detector-noise processing clears the previous noise result and removes
  the stale spectrum download.

The UI retains the Python API's default `simulation_time_s=30`, then scales
counts to the selected live time. An earlier change tying simulation duration to
live time was reverted because it made long acquisitions unnecessarily expensive.
A UI regression check uses a live time of 1,000,000 seconds and verifies that it
does not override the simulation-duration default. Runtime still depends on the
photon rate during the simulated 30 seconds. The returned spectrum estimates
counts at the requested live time; its statistical fluctuations come from the
shorter simulated period. The Python API permits an explicit simulation duration.

A dedicated running two-node Slurm job (462) was cancelled through the
controller's SIGTERM path. The controller exited with status 143, its manifest
became `cancelled`, the Slurm queue no longer contained the job, and no result was
published. Its evidence is in `cancel-check/result.json`. Other jobs were not
cancelled.

### Pile-up

All three tests in `tests/test_pileup_model.py` passed: exact window-boundary
behavior, chunk invariance, energy conservation, and high-rate acceptance.
Poisson samples of 200,000 arrivals at rates 0.01, 10, 100 and 500 per microsecond
matched the implemented fixed-window acceptance fraction
`1 / (1 + rate * window)` for a 0.1 microsecond window. This validates the
implementation of that model, not its agreement with a particular detector.

### Geometry/material/source coverage

Each row below used 20,000 primary events. ROOT energies and weights were finite,
energies stayed within the source maximum, histogram and ntuple weights agreed,
and no geometry overlap warnings or fatal exceptions occurred.

| Configuration | Recorded rows | Weighted hits | Biasing warnings |
| --- | ---: | ---: | --- |
| Fe, 0.001 mm, 20 kV | 5164 | 3.0588 | None |
| Cu, 1 mm, 80 kV, both biasing modes | 1269 | 12.7997 | BIAS.GEN.04 / BIAS.GEN.06 |
| Same Cu, splitting only | 1231 | 12.3100 | None |
| Same Cu, both modes disabled | 13 | 13.0000 | None |
| Al, rectangular detector without housing | 1672 | 1.1285 | None |
| Circular Fe sample, rectangular housing aperture | 1451 | 10.6457 | BIAS.GEN.04 / BIAS.GEN.06 |
| Custom Cu/W sample, 120-degree source azimuth, external Al filter | 698 | 6.3553 | None |

An initial custom-sample test at 60-degree source azimuth yielded no detector
hits: recorded primary paths showed absorption in the detector housing before
reaching the sample. Moving the source to 120 degrees cleared the beam path.
This is a physical placement constraint, not a volume-overlap error; a geometry
can pass overlap checks while a housing blocks illumination.

The forced-collision warnings reported zero non-interaction probabilities and
zero accumulated free-flight weight. Geant4's
[biasing interface](https://raw.githubusercontent.com/Geant4/geant4/v11.4.2/source/processes/biasing/generic/src/G4BiasingProcessInterface.cc)
warns for nonpositive non-interaction weight; its
[free-flight operation](https://raw.githubusercontent.com/Geant4/geant4/v11.4.2/source/processes/biasing/generic/src/G4BOptnForceFreeFlight.cc)
also warns when accumulated weight is at or below `DBL_MIN`. The logs are
consistent with a numerically negligible transmission branch, but these tests
do not establish that all effects of those warnings are harmless.

The Cu weighted totals were consistent within their event-based uncertainties:
12.7997 +/- 0.6652 with forced interaction and splitting, 12.3100 +/- 0.3789
with splitting only, and 13 +/- 3.6045 without either. Disabling interaction
biasing while retaining splitting removed the warnings in that tested case.
No toolkit warnings were suppressed and no global biasing defaults were changed.

The configuration results are in `configurations/results.json`; per-case ROOT
files, macros and logs are beside it. UI and pile-up logs are at the validation
directory's top level. Python compilation checks passed after the fixes.

### Outstanding scope

- Forced-collision zero-weight warnings in the identified configurations remain
  a numerical limitation requiring attention before claiming universal validation.
  Splitting-only operation was clean in the tested thick-Cu configuration.
- Experimental spectra are needed to validate absolute intensities and physical
  detector response. None were supplied for comparison.
- Sample tilt remains excluded.
- AppTest checks widget/session behavior and CSV contents. Actual browser download
  transport, rendering, and remote visualization access were not exercised.
