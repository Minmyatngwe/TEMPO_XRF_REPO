# Final Roihu-to-local transfer and combination

The user chose to transfer/combine the datasets only after both campaigns finish.
The tools below have been prepared and tested on small synthetic files. No live
production dataset has been exported, transferred or merged by the assistant.

## What matches

Both writers store clean Geant4 detector events under:

```text
/simulations/simulation_id_<ID>/
    parameter_json
    geant4_parameters_json
    events/EventId
    events/rootId
    events/Energy
    events/Weight
```

Both store `beam_on`, `completed`, `spectrum_yield` and `spectrum_se` as group
attributes. Reading the closed local `shard_0.h5` confirmed EventId int64,
rootId int32 and float64 Energy/Weight, with 997 completed groups. Source
inspection confirmed the matching Roihu writer. The sample-material, tube and
detector factory ASTs matched the original Roihu transfer archive exactly.

| Aspect | Local campaign | Current Roihu campaign |
| --- | --- | --- |
| Packaging | Many simulations in each `shard_N.h5` | One `row_NNNNNN.h5` per case |
| Sampling inputs | Existing 3,517 assigned cases | 7,919 new configurations |
| Simulation IDs | Planned 0–3516 | Planned 3517–11435 |
| Event ID scope | Rebased across batches within each case | Same |
| Primary batch size | 250M | 250M |
| Numerical target | 0.4% relative SE of total-spectrum yield | Same |
| Photon cap | Legacy `<=` loop can reach 3.25B | Strict 3B |
| Quality metadata | Mean/error stored; no explicit precision flag in inspected local group | Adds `precision_met` and `stop_reason` |
| Additional metadata | Inputs and compiled configuration | Also plan signature, batch records and checksums |

Use each case's actual `beam_on`; neither merge nor noise processing should
assume identical counts. A capped case is operationally complete without
necessarily meeting precision. Rejections remain in the manifest and are not
invented as successful HDF5 cases.

## Physics equivalence still needs checking

The current local `physicsList.cpp` adds `G4UserSpecialCuts` for electrons and
a 400 eV sample-region limit. That addition was absent from the original source
archive transferred to Roihu. The current local `geant4_code/build/sim` links
`G4UserSpecialCuts`; the old `build_cluster/sim` does not, and the current shard
launcher uses `build/sim`. The current binary's timestamp was 12 November.

This identifies a possible implementation difference, not the exact binary
used by every historical local case. A matching JSON configuration alone cannot
prove the same compiled physics implementation. Roihu's current binary and
source must be audited, and a paired validation can assess whether a difference
matters for the intended energy range. The combination tool preserves provenance
and labels physics equivalence `not_verified`; it does not harmonise physics.

After uploading `cluster_jobs/campaign_data.py` to the Roihu working folder,
this read-only audit can be run at any time:

```bash
python3 campaign_data.py audit \
    --repo /projappl/project_2020793/tempo_xrf/TEMPO_XRF_REPO
```

The same command on management uses `/srv/cluster/TEMPO_XRF_REPO`. It reports
current binary/source hashes, whether the binary links the special-cuts process
and whether the source mentions the 400 eV limit. It does not modify or rebuild
anything and does not establish per-case historical binary identity.

## 1. Finish and validate both campaigns

Wait until all producers have exited, outputs are closed and failed tasks have
been resolved or explicitly classified. An empty Slurm queue alone does not
establish successful completion. In Roihu, every planned case must have either
a valid success marker or a rejection marker before final export is allowed.

Local shards are append-written by the campaign. Do not merge them while the
local producer might reopen them, even between case writes. The tool uses normal
HDF5 locking and does not disable it. The final local CSV and rejection records
should be retained alongside the original local campaign for completeness review.

## 2. Create a final export on Roihu

In the Roihu terminal, after its campaign has finished:

```bash
campaign_dir=/scratch/project_2020793/tempo_xrf/parallel_generation_20261116/generated_3136346/simulation_campaign_be3a96798b8b
export_dir=/scratch/project_2020793/tempo_xrf/roihu_final_3138711
python3 campaign_data.py export-roihu \
    --campaign-dir "$campaign_dir" \
    --output-dir "$export_dir"
```

The output folder must not already exist. It includes completed HDF5 files,
frozen inputs/plan, success and rejection records, batch JSON metadata, a current
producer audit and `MANIFEST.json` with file sizes and SHA-256 checksums.
Hard links to immutable HDF5 results avoid a second large copy on CSC storage;
create the export on the same scratch filesystem. Other metadata is copied.
Do not edit linked HDF5 files; the output is a transfer view of published data.

The completed HDF5 files already contain the clean detector events, configuration
and statistics needed by the downstream noise bridge. To additionally retain raw
ROOT files, logs and macros for completed cases, add `--include-raw`. This makes
the transfer larger. Original source data remains on CSC; nothing is deleted.

## 3. Transfer through the existing Windows connection

The management node is offline. Use the established route:

```text
Roihu export -> Windows laptop -> management shared storage
```

Run from Windows PowerShell with the existing valid CSC certificate:

```powershell
scp -r -o IdentitiesOnly=yes -o CertificateFile="$env:USERPROFILE\.ssh\cert.pub" -i "$env:USERPROFILE\.ssh\csc_roihu" guptaaks@roihu-cpu.csc.fi:/scratch/project_2020793/tempo_xrf/roihu_final_3138711 "$env:USERPROFILE\Downloads\"
```

Use the export's `transfer_bytes` report to check staging capacity first. Upload
that downloaded folder through the management VS Code connection into:

```text
/srv/cluster/TEMPO_XRF_REPO/Campaign/imports/roihu_final_3138711
```

This avoids relying on direct internet access from management or the previously
unreachable management private address from Windows. Downloaded HDF5 hard links
become ordinary independent files on the destination.

## 4. Verify the transferred files on management

```bash
cd /srv/cluster/TEMPO_XRF_REPO
.venv/bin/python cluster_jobs/campaign_data.py verify \
    --export-dir Campaign/imports/roihu_final_3138711
```

All declared files must exist and match their size/checksum. Incomplete or
corrupted transfers are refused. Keep the CSC originals until the local copy
and combined dataset have been reviewed.

## 5. Combine into a new dataset after local execution has finished

```bash
.venv/bin/python cluster_jobs/campaign_data.py merge \
    --local-dir Campaign/simulation_clean_fixed_density \
    --local-writes-finished \
    --roihu-export Campaign/imports/roihu_final_3138711 \
    --output-dir Campaign/combined_clean_final
```

This writes new `shard_N.h5` files grouped by simulation ID in intervals of
1,000. It copies whole simulation groups, preserves original events/metadata,
adds source-system/file provenance and writes `index.csv` plus
`MERGE_COMPLETE.json`. The final output directory appears only after all copies
have passed validation. Originals are never overwritten.

Checks include unique simulation IDs, completed flags, required datasets,
consistent lengths, finite nonnegative energies/weights, primary-ID bounds and
agreement of weighted total-spectrum yield with the saved value. Duplicate IDs
stop the operation; they are not silently averaged or renumbered. Event IDs stay
local to their simulation group. Different configurations are combined as
separate cases; their spectra and histories are not pooled together.

Use only one final export of this Roihu campaign. Combining overlapping exports
or adding the earlier first-850 Roihu campaign could repeat local IDs; the tool
will reject those duplicates.

Point later detector-noise manifest generation at the new combined directory.
`Campaign/make_noise_param.py` currently scans the original
`simulation_clean_fixed_density` directory, so it will not automatically discover
the combined files. The clean HDF5-to-ROOT bridge was tested successfully with a
merged Roihu case; a full noise production campaign was not run by this work.

Six offline tests passed for final-export readiness, checksums/corrupt transfers,
duplicate/incomplete case rejection, invalid events, preserved data/provenance,
and reading a merged Roihu group through the existing clean-to-noise ROOT bridge.
