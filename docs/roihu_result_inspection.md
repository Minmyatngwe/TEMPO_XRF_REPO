# Inspect the running Roihu campaign

The user reported 2,275 success markers out of 7,919 cases on 17 November 2026,
and had previously reported 51 running array tasks. At 32 CPUs per task that
earlier snapshot represented 1,632 allocated CPUs. Independent cases ran
concurrently, and each could stop at its numerical target rather than spending
the full cap. These facts explain why many cases could finish overnight, but do
not establish that every case met precision or that the physics was calibrated.

The criterion remained 0.4% relative Monte Carlo standard error for total-spectrum
yield, with 250M-primary batches and a 3B-primary cap. It was not the separate
5% per-window adaptive criterion. A success marker described a completed saved
case; `precision_met` and `stop_reason` described its numerical outcome.

## Use the portable inspector

Download `cluster_jobs/roihu_inspect_results.py` from management and upload it to
the current Roihu working folder. It can stay outside the installed repository
and does not change any hashed source or active simulation files.

```bash
module load python-data/3.12-14.10
source /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO/.venv_roihu/bin/activate
campaign_dir=/scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_3136346/simulation_campaign_be3a96798b8b
python roihu_inspect_results.py --campaign-dir "$campaign_dir"
```

The default reads small marker/progress files and verifies one selected completed
HDF5 checksum and its content. It checks the frozen input checksum, separates
completed/precision-pass/precision-fail/rejected/incomplete records, and labels
invalid status records. Incomplete includes queued, running and failed cases;
the inspector does not query Slurm or label every incomplete case a failure.

For the selected case it checks the HDF5 plan signature, completion metadata,
simulation ID, primary/batch counts, event-column lengths, finite nonnegative
energies/weights, event bounds and agreement of total plotted yield with the
stored spectrum yield. It reports exposure-independent primary count, batches,
relative SE, stop reason and summed native transport seconds. Native transport
seconds exclude Python preparation, reduction, archiving and scheduler waiting.

Outputs are written in a new `inspections/review_<id>/` directory:

- `summary.json`: overview and selected-case metadata, including original inputs.
- `summary.csv`: one status row per configuration.
- `spectrum.png`: selected raw weighted detector response.
- `spectrum.csv`: energy-bin centres and weighted yield per primary.

Open `spectrum.png` in VS Code Explorer. The raw spectrum has no added detector
broadening, pile-up or physical acquisition scaling. Its channel values are
weighted Monte Carlo yields, not a sampled physical count acquisition. No
independent-Poisson error bars are invented from weighted descendants.

To select a particular frozen CSV row, for example row 200:

```bash
python roihu_inspect_results.py --campaign-dir "$campaign_dir" --row-index 200
```

That is a row index, not a simulation ID. The actual simulation ID is retained
in the summary. A requested incomplete row is refused.

## Check every completed file

```bash
python roihu_inspect_results.py --campaign-dir "$campaign_dir" --verify-all
```

This additionally reads every completed HDF5 to compare its SHA-256 with its
success marker. It can take substantial I/O time. Run it once when needed rather
than placing it in a frequent watch loop. It does not revalidate every retained
batch ROOT, every spectrum's contents or experimental accuracy. The default
clearly reports that all-file checksum verification was not requested.

Four offline tests passed using synthetic HDF5: pass/cap/rejection/incomplete
classification, weighted spectrum normalization and the excluded upper edge,
checksum/input corruption detection, and end-to-end PNG/CSV/JSON generation
without changing the saved HDF5. Live Roihu results were not directly available
to the assistant; the user's inspection output is still needed for actual
scientific assessment.
