# CSC Roihu versus management cluster: matched worker-normalized comparison

Analysis date: 11 November 2026.

## Conclusion

For the matched simulation batches in the supplied exports, **CSC Roihu achieved 4.07× higher native transport throughput per configured worker thread**. Equivalently, it required **75.41% fewer worker-seconds** for the same matched number of primary photons.

This is a comparison of configured worker-thread capacity multiplied by elapsed native execution time. It is **not a measured physical-core benchmark**, CPU-utilization measurement, or whole-campaign calendar-time speedup.

## Input files and completion status

The three supplied input snapshots were read without modifying them:

- `roihu_transport.csv`
- `cluster_transport.csv`
- `roihu_cpu_accounting.psv`

| Input | Cases represented | Batches | Primary photons |
| --- | ---: | ---: | ---: |
| Management transport export | 200 | 723 | 180.75 billion |
| Roihu transport export | 199 | 700 | 175.00 billion |
| Matched comparison | 199 | 699 | 174.75 billion |

The 200-task Roihu wave's accounting contains **199 COMPLETED tasks and one CANCELLED task, 2994127_161**. Case 161 has no success-marked entry in the supplied Roihu transport CSV and is excluded from performance matching. The previously completed pilot, case 0, is separate and is not part of these case-1-through-200 exports. Therefore there are 200 successfully completed cases if that pilot is included, but not 200 successful tasks in this wave.

The accounting snapshot has no RUNNING or PENDING records for this wave. It is a historical export, not a live query for other jobs. No jobs were submitted, changed or cancelled during this analysis; no simulation data was deleted. The user's requested stopping point is the finished first wave; later waves need not be submitted.

## Matching and validation

Each matched row has an identical **case index, batch index and primary-photon count** on both systems. All matched batches contain 250,000,000 primaries. Their total is 174,750,000,000 primaries.

Validation checked duplicate case/batch keys, positive finite timings and event counts, valid case indices, and consistency of the precomputed rate with photons divided by worker-seconds. There were no mismatched photon counts among shared case/batch keys.

Excluded rows:

- **24 management-only batches**: case 161 batch 0, plus 23 batch-12 records beyond the Roihu runner's 3B cap.
- **One Roihu-only batch**: case 131 batch 10.
- No absent or cancelled case was assigned zero elapsed time.

Different random seeds and stopping outcomes can produce different batch counts. Comparing the unmatched grand totals would mix different work and would not be the comparison reported here. The source parameter CSV had previously been checked against the transfer archive, but these transport CSVs do not themselves contain compiled configuration or source-spectrum hashes; case/batch matching alone is not a fresh verification of every binary, spectrum or physics setting.

## Native transport results

| Metric, same matched work | Management cluster | CSC Roihu |
| --- | ---: | ---: |
| Matched cases | 199 | 199 |
| Matched batches | 699 | 699 |
| Primary photons | 174.75 billion | 174.75 billion |
| Transport worker-hours | 19,351.09 | 4,758.83 |
| Photons per worker-second | 2,508.47 | 10,200.35 |
| Million photons per worker-hour | 9.03 | 36.72 |

The aggregate rate is **sum of matched photons / sum of matched worker-seconds**, not an arithmetic mean of batch rates.

The exporters define worker-seconds as:

```text
Management: sum(successful native shard process seconds × workers per shard)
Roihu:      sum(successful native batch process seconds × workers per case)
Worker-hours = worker-seconds / 3600
```

Management used 75 configured workers per native shard; Roihu used 32 workers per case. These native intervals include the simulator's own startup and I/O. They exclude scheduler queue waiting and Python-side preparation, reduction and final HDF5 publication. Management ROOT merging is also outside its native shard timing.

### Consistency across cases

Aggregating the common batches separately for each case:

- Median Roihu/management worker-normalized speedup: **4.01×**.
- Middle 50% of case ratios: **3.85–4.26×**.
- Observed minimum–maximum: **1.74–5.97×**.
- Roihu's matched native worker-normalized rate was higher for **all 199 compared cases**.

A second comparison using **only batch 0 of every available case** gives **3.95×** aggregate speedup over 49.75B primaries. This supports the result without weighting cases according to how many later stopping batches they required.

## Whole-job Roihu accounting: a separate measurement

All 200 exported job records have AllocCPUS=32 and CPUTimeRAW=ElapsedRaw × AllocCPUS.

| Accounting scope | Allocated CPU-hours |
| --- | ---: |
| 199 completed wave tasks | 4,787.93 |
| Cancelled task 161 | 225.86 |
| Entire 200-task wave, including cancelled work | 5,013.79 |

The cancelled task's allocated CPU time is included in the all-wave total but not treated as successful production throughput.

`CPUTimeRAW` is allocated CPU-seconds, not a measurement that every CPU was busy. All **200 TotalCPU fields are 00:00:00** in this export, so measured CPU consumption/utilization is unavailable here; it must not be interpreted as zero real CPU use.

The completed tasks' summed elapsed time divided by 199 is **45.11 minutes per case**. This average is not the campaign's calendar duration: tasks overlapped, and the throttle changed from four to a larger value. The exported columns do not include start/end timestamps, so a complete-wave makespan cannot be reconstructed reliably from this file alone.

There is no matching management Slurm allocated-CPU export in these inputs. Therefore this report does **not** claim a measured comparison of whole-workflow allocated CPU-hours, including all management controller/analysis costs, between the two systems.

## Physical cores and interpretation

The management nodes have 40 physical cores and 80 logical hardware threads, and these runs used 75 simulation workers per shard. Roihu's allocation and worker counts must not be equated automatically with the same number of management physical cores.

The observed **4.07×** result is consequently best described as **simulation throughput per configured worker-thread-hour under these actual execution layouts**, not a claim that each Roihu physical core is exactly 4.07× faster. CPU placement/SMT, compiler/build flags, library versions, initialization granularity, node sharing and I/O can affect the comparison. Establishing a controlled physical-core ratio would require matched core placement and implementation settings.

Changing array concurrency changes how much work proceeds simultaneously. It does not by itself multiply per-worker performance, and the 4.07× number must not be multiplied again by the number of cases or nodes to claim a per-core ratio.

## Reusable matched data

The full 699-row table is in [roihu_cpu_comparison_matched.csv](roihu_cpu_comparison_matched.csv). It contains both systems' worker-seconds, worker-hours, per-worker rates and speedup for each common case/batch.

For metric definitions, see [Slurm sacct documentation](https://slurm.schedmd.com/sacct.html), particularly CPUTimeRAW, AllocCPUS and TotalCPU.

