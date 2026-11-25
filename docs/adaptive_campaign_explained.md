# Why we are calculating a different photon budget for each simulation

1. **The problem we want to solve**

   We want a useful XRF simulation dataset across many combinations of tube
   voltage, geometry, filters, windows, sample composition and detector settings.
   Running 150 million photons for every combination can waste computing time
   on easy cases while still leaving difficult cases poorly sampled.

   Our goal is to measure how much simulation work each case needs. Easy cases
   should finish early. Difficult cases should receive additional photons within
   an agreed limit. Cases that remain weak should retain their composition labels
   and carry clear quality flags.

2. **There are two different sampling questions**

   LHS, random selection and log-LHS determine **which input configurations we
   test**. LHS spreads numerical inputs across their ranges; logarithmic sampling
   spreads values on a multiplicative scale. Random selection chooses categories
   such as materials or shapes.

   Photon budgeting determines **how many simulated photons we spend on each
   chosen configuration**. Our adaptive procedure addresses this second question.
   It does not decide which input-sampling method is best.

   The current campaign contains 221 existing configurations. We preserved their
   physical inputs. This is not a newly generated design covering every range
   originally proposed. Some detector dimensions and materials are fixed in that
   existing sample set.

3. **We first investigated why one case was so weak**

   The original test remained poorly sampled even after 150 million photons.
   We inspected the actual Geant4 geometry and found that the central beam passed
   through the nickel detector housing before reaching the sample.

   We then made a separate diagnostic copy, changing only the detector elevation
   to move it away from the beam. With five million photons, the main Au, Pd and
   Sn energy windows reached roughly 2–3% numerical uncertainty. The weak Cd trace
   remained recorded but did not meet the precision target.

   This showed that geometry matters greatly. More photons reduce numerical
   uncertainty, but do not repair an obstructed beam or create missing excitation
   energy. The diagnostic copy represents a different physical arrangement; its
   result must not replace the original case's result. Also, an absence of solid
   overlap warnings does not prove that a beam is unobstructed.

4. **We tested several ways to estimate photon requirements**

   We built a pilot program that measures uncertainty from an actual small run.
   A six-case study then demonstrated that some configurations remain unresolved
   even after reaching a 25-million-photon test cap. Those cases were retained.

   We also built a preliminary input-only predictor using 295 unique historical
   configurations and 24 new detector-calibration cases. It could predict a
   budget before transport, but had limited coverage: it issued recommendations
   for 17 of 64 held-out cases, and 16 covered their measured reference needs.

   The earlier **23.8-million-photon recommendation belonged to one clear-beam
   example** and included a conservative margin. It was never a universal count.
   Because the predictor cannot reliably cover every combination, the campaign
   now uses direct pilot measurements to make its decisions.

5. **The calculation each simulation now performs**

   Each case starts with five million primary photons. The worker measures
   relative numerical uncertainty in the required peak windows and estimates:

   ```text
   Total photons needed ≈ photons already simulated
                          × (measured uncertainty / target uncertainty)²
   ```

   For example, if five million photons give 10% uncertainty and we want 5%:

   ```text
   5 million × (10 / 5)² = 20 million photons total
   ```

   That means approximately 15 million additional photons before a safety margin.
   Four times as many photons approximately halves the uncertainty. When several
   windows control stopping, we use the largest estimated requirement.

   The worker adds independent batches, includes a 20% margin in projected
   top-ups, and checks the result again. Batches are bounded in size. Estimates
   require at least 100 contributing primary histories and sufficiently stable
   statistics. Too few detections, nonpositive net signals or unstable errors
   remain **unknown** and trigger further exploration within the limit.

   ```mermaid
   flowchart TD
       A[One sampled configuration] --> B[Run 5M photons]
       B --> C[Measure numerical uncertainty]
       C --> D{Target reached?}
       D -->|Yes| E[Save spectrum, budget and flags]
       D -->|No, budget remains| F[Add independent photons]
       F --> C
       D -->|Cap or batch limit| E
   ```

6. **What the 5% target actually means**

   The default target is 5% relative Monte Carlo standard error in the required
   local energy windows. Required elements currently have at least 1 wt% of the
   whole sample. Traces remain monitored and retained, but do not force every
   simulation to continue indefinitely.

   We subtract a local background estimate using neighbouring energy windows.
   This is an energy-window statistic, not a full fit separating overlapping
   elemental lines. Housing fluorescence and neighbouring lines can contribute.

   Five percent therefore does not mean 5% accuracy in inferred concentrations,
   a guaranteed visible trace peak, or a rigorous sequential confidence guarantee.
   It describes numerical uncertainty in the chosen simulation statistic.

7. **How we keep the statistics and data consistent**

   One primary photon can generate multiple weighted descendants. Counting those
   descendants as independent observations would make uncertainty appear too
   small. We group their contributions by original primary before calculating
   variance, including primary photons that produced no detector rows.

   Every additional batch has a new recorded random seed pair. Pilot photons are
   retained in the final spectrum. We combine raw statistical moments rather
   than averaging error bars, and offset event IDs when merging ROOT files so
   separate batches cannot accidentally become one history.

   Frozen inputs, code and binary hashes, success markers and ROOT checksums
   support reproducibility. Completed batches can be verified and reused on a
   restart. Failed or unfinished batches do not become completed case results.

8. **What happens when a case remains weak**

   The usual per-case maximum is 150 million photons, with an eight-batch limit.
   The original manifest's `beam_on` value now acts as that maximum in adaptive
   mode. A smaller limit can be imposed for testing.

   Reaching the cap does not mean the case needs exactly that number. A reliable
   estimate can exceed the cap; an unreliable estimate stays unknown. We keep the
   spectrum, composition and flags such as “budget exhausted,” “required precision
   not met,” or “geometry review needed.”

   A complete worker test confirmed this behaviour. The clear case stopped at
   five million photons, with its largest required error at 2.80% and an estimated
   requirement around 1.57 million. The pilot had already spent five million, so
   that smaller estimate does not undo work. The weak case reached its
   ten-million test cap and was saved with an unknown requirement and flags.
 
9. **How all 20 nodes share the campaign**

   We changed the routing from three uneven groups into 221 independent tasks,
   one per existing configuration. The plan allows 20 cases to run concurrently,
   using 80 worker threads per node. A free node is assigned another queued case.
   These are logical worker threads, not 80 physical cores per node.

   Parallel execution reduces elapsed time. It does not change the precision
   target or make a difficult configuration need fewer photons.

   Campaign array **31418** initially exposed a software mismatch: only the first
   node had the required system Python 3.11 interpreter. We copied the working
   runtime into a private shared directory, checked it on all 19 affected nodes,
   and retried only the startup-failed tasks as array **31643**. All 20 nodes were
   observed running these cases. This repair changes the software launch path;
   the physics inputs and numerical worker are unchanged.

   The original first case finished successfully at **75.63 million photons**,
   with an estimated requirement of **62.08 million** and the target met. The
   actual count exceeds the estimate because work is added in batches with a
   safety margin. That result is preserved. Report job **31644** waits for the
   campaign and assembles the combined budget table automatically.

   The first two finalized campaign results already illustrate the difference:

   | Configuration | Photons actually used | Estimated requirement | Required precision met |
   | --- | ---: | ---: | --- |
   | `SIM_000000` | 75,626,357 | 62,082,654 | Yes |
   | `SIM_000026` | 10,000,000 | 7,022,054 | Yes |

   Both also flag monitored windows that remain below target. Passing the
   required major-element windows does not imply that every trace is precise.

   The full campaign finished on 31 October 2026. The all-node run took about
   1 hour 27 minutes. Review on 2 November verified all 221 saved cases: **71**
   met the required target and **150** exhausted their 150M cap. Of the latter,
   **28** have estimates above the cap and **122** remain unknown. The campaign
   saved 23.49% of primary histories against fixed 150M for every case. **41**
   configurations have a geometry flag, including four that met the numerical
   target. These results demonstrate adaptive stopping and its limits; the
   capped cases still need investigation. The detailed review and the Parquet
   joining inputs to results are in
   `Campaign/adaptive_all_nodes_20261030/review_20261102/`.

10. **What to read in the results**

    The combined CSV links each simulation ID back to its frozen input settings:

    | Field | Meaning |
    | --- | --- |
    | `total_events` | Actual photons simulated, including the pilot. |
    | `estimated_required_events` | Estimated requirement; blank means unknown. |
    | `precision_met` | Whether the required windows reached the target. |
    | `stop_reason` | Why photon generation stopped. |
    | `quality_flags` | Numerical or geometry issues to consider. |
    | `run_status` | Whether execution and storage finished. |

    A completed run can still have `precision_met=False`. Missing or failed tasks
    have empty counts and an explicit incomplete status. HDF5 files retain raw
    spectra, errors, labels, actual photon counts and the complete merged ROOT
    payloads. The full campaign results are not available until its tasks finish.

    Current, acquisition time, FWHM and pulse processing belong to the later
    detector-noise stage. This campaign measures numerical sampling requirements
    before that stage. Its useful answer is a separate measured budget or an
    explicit unresolved result for each configuration, together with the data
    needed to understand that decision.

    A short explanation to share: “We give every configuration a small trial,
    measure how noisy its simulated signal is, and add photons until the main
    signal windows are precise enough or the budget is exhausted. We keep weak
    cases with flags. This gives each configuration its own measured photon
    budget while avoiding unnecessary work on easier cases.”
