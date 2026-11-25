# Development and Validation of the RoboAI XRF Simulation Workflow

### Satakunta University of Applied Sciences – RoboAI Academy

**Assignment:** RoboAI Academy, Satakunta University of Applied Sciences

**Project group:** Min Myat Ngwe and Akshat Gupta

**Supervisors:** Toni Aaltonen and Kimmo Viitala

**Report date:** 16 November 2026

# 1 Starting point/problem

The project focused on improving an existing X-ray fluorescence (XRF) simulation platform for RoboAI Academy at Satakunta University of Applied Sciences. The software combined a Streamlit interface, Python configuration models, a Geant4 C++ simulator and a detector-response pipeline. The interface described the experiment, Geant4 simulated particle transport, and ROOT files stored detector events for spectrum processing. [1,2]

The main problem was maintaining a reliable connection between these components. Interface changes had to reach the simulator correctly, distributed outputs had to preserve event identities and weights, and incomplete runs had to remain distinguishable from complete results. Deployment failures also arose from incompatible Python environments, missing runtime libraries, hostname resolution and incorrect paths in Slurm scripts.

Large campaigns presented a second challenge. Equal photon counts produced different statistical quality across configurations, and some weak signals resulted from obstructed geometry. More computing effort could reduce sampling error, but it could not repair an unsuitable physical arrangement. [2–4]

# 2 Project definition

The project extended the existing platform into a more dependable and efficient simulation workflow. Its objectives were to:

- Connect configuration, compilation, execution and results consistently through the interface.
- Improve distributed execution, monitoring, cancellation and validated result merging.
- Check exposure scaling, detector response and event-based statistical uncertainty.
- Investigate configuration-specific photon requirements and implement adaptive budgeting.
- Benchmark execution settings, develop the Roihu workflow and document operating procedures.

The scope covered software consistency and numerical performance. Experimental calibration of absolute intensities and physical detector response remained outside the completed validation.

<!-- page-break -->

# 3 Project team responsibilities and learning objectives

Min Myat Ngwe and Akshat Gupta worked on investigation, interface integration, cluster execution, validation and documentation. Toni Aaltonen and Kimmo Viitala supervised the project.

Learning objectives included understanding XRF geometry and spectra, connecting Python and C++ components, operating Slurm, calculating uncertainty and comparing performance. The team also developed troubleshooting and technical reporting skills.

# 4 Techniques: a theoretical review

## 4.1 X-ray fluorescence and geometry

XRF provided the physical basis of the simulation. An incident X-ray could remove an inner-shell electron. During atomic relaxation, an electron from a higher shell could fill the vacancy and emit a characteristic X-ray. Characteristic energies helped identify elements, while attenuation and competing relaxation processes influenced the resulting spectrum.

The detected signal depended on source energy, composition, thickness and placement. Windows, filters and housing affected the photon paths. Weak signals could indicate insufficient sampling, poor excitation or obstruction, each requiring a different remedy. [3,4]

![Conceptual XRF arrangement](figures/01_xrf_principle.png)

*Figure 1. Source, sample and detector relationships. The drawing illustrated the principle rather than a measured project geometry.*

## 4.2 Monte Carlo transport and weighted histories

Geant4 followed primary photons and their descendants through sampled interactions. Biasing and secondary splitting improved sampling through statistical weights. Correlated descendants were grouped by original primary when calculating uncertainty, including histories with no detections.

For stable statistics, standard error decreased approximately as the inverse square root of primary count. Four times as many primaries approximately halved numerical error. This relationship supported photon-budget projections without establishing physical accuracy. [3–5]

<!-- page-break -->

## 4.3 Python models and the interface

Python models represented the experiment and validated its settings. The frontend builder converted Streamlit state into library objects; compilation generated the configuration and macro for Geant4. The live simulation remained in session state, and relevant input changes invalidated the compiled configuration. This reduced the risk of running an outdated setup. [1]

## 4.4 Slurm and scientific output files

Slurm scheduled independent chunks or cases with private outputs, logs and random seeds. Success markers identified clean exits with valid output, and event identifiers were rebased before merging. ROOT retained events, HDF5 stored campaign results, and CSV tables supported analysis. Frozen inputs and checksums supported reproducibility. [2,6]

![End-to-end simulation workflow](figures/02_workflow.png)

*Figure 2. The workflow connected experiment settings, Geant4 execution, checked output and detector-response processing.*

## 4.5 Detector response

The source spectrum was compiled at a reference exposure of 1 mAs. Later processing applied physical current multiplied by live time, energy broadening and pile-up. Full width at half maximum (FWHM) described resolution, while gain and offset defined the channel energy scale. Reproducible noise processing used the API's random-seed control. Scaling a shorter simulated acquisition to a longer live time retained the shorter simulation's fluctuations. [3,8]

## 4.6 Adaptive photon budgeting

A pilot measured numerical uncertainty before independent top-up batches were added. The approximate projection was: required primaries = simulated primaries × (measured relative error / target error)². A five-million-primary pilot at 10% error therefore implied about twenty million total primaries for 5% error, before a safety margin. Unstable or insufficient signals retained an unknown requirement. [4,5]

<!-- page-break -->

# 5 Actors

RoboAI Academy provided the project context, and Toni Aaltonen and Kimmo Viitala served as supervisors. The work used the local managed cluster and a separate Roihu environment. Geant4, Streamlit, SpekPy and scientific Python libraries supplied the technical tools.

# 6 Progress of the project

## 6.1 Workflow investigation and deployment

The team first traced settings from the interface through Python models to the simulator and output pipeline. The shared production checkout was established, a compatible Python environment was used, and offline startup checks clarified the required launch conditions. A placement-factory workaround preserved the expected orientation when the returned field was missing. [1,2]

Cluster troubleshooting separated several failures. Hostname resolution caused delayed Slurm queries, missing Xerces libraries prevented execution on three nodes, and a launcher incorrectly derived the repository path from Slurm's spooled script. Explicit repository arguments and consistent node dependencies repaired these problems. An eight-node smoke test completed 100 events per node and merged all 800 events. A paired benchmark measured 1.265 times the throughput with 80 workers compared with 40 for the tested workload. [2]

## 6.2 Execution safety and validation

The cluster path gained selectable nodes, isolated runs, recorded seeds, checked merging and cancellation handling. Partial results remained separate from published output. Later job-array chunking allowed available nodes to receive more work. A dedicated cancellation test removed its Slurm job and published no result.

Backend checks improved source defaults and rejected invalid housing-related placements. Detector-response corrections retained the final pending pile-up pulse, returned channel centres and aligned exposure metadata. A 100,000-photon response sample matched the requested 140 eV FWHM at 5.9 keV. Frontend checks covered compile/run gating, stopping, changed inputs and stale results. [3]

A local end-to-end check completed configuration, compilation, 20,000 events, detector-noise processing and HTML output. A later distributed check completed 1,000 events on each of 20 nodes; its 143 merged rows matched the source shards, including offsets, energies and weights. These checks supported software consistency rather than experimental calibration. [3]

## 6.3 Weak configurations and budget prediction

A configuration remained weak after 150 million primaries because the beam crossed the nickel detector housing. In a separate diagnostic geometry, moving the detector away from that path brought the main Au, Pd and Sn windows to approximately 2–3% numerical uncertainty with five million primaries; the weak Cd trace remained unresolved. [4]

An input-only predictor was also investigated. It issued 17 recommendations for 64 held-out configurations, and 16 covered their measured reference requirements. Its limited coverage supported using direct pilot measurements for campaign decisions. [5]

<!-- page-break -->

## 6.4 Adaptive campaign

The adaptive worker started with five million primaries and added independent batches until required energy windows reached 5% relative standard error or a limit was reached. Required elements had at least 1 wt% of the sample; traces remained monitored. Usual limits were 150 million primaries and eight batches. [4]

The 221 configurations were scheduled across a later 20-node environment. Missing Python interpreters caused startup failures on 19 nodes. A shared private runtime repaired the launch environment, and only failed tasks were retried. The physical inputs and numerical worker were preserved.

The campaign finished on 31 October 2026 in 1 hour 26 minutes 47 seconds. Of 221 cases, 71 met the required target and 150 reached their cap. Among capped cases, 28 had finite projections beyond the cap and 122 remained unknown. The campaign used 25.36 billion primaries, compared with 33.15 billion for fixed 150-million-primary allocations: a reduction of 23.49%. Geometry flags affected 41 cases, including four numerical passes. [4]

![Adaptive campaign outcomes](figures/04_campaign_results.png)

*Figure 3. The campaign reduced primary-history use while preserving capped cases and their unresolved status.*

## 6.5 Roihu deployment and performance

A separate Roihu deployment initially crashed in gamma directional splitting. A debugger located the failure, and a required guard against null secondary pointers was applied to the private Geant4 build. A repeated 1,000-primary smoke test then passed. Benchmarks at 8, 16 and 32 workers measured median transport times of 9.317, 5.494 and 3.496 seconds per million primaries. Thirty-two workers was the fastest tested setting. [6]

The Roihu runner used 250-million-primary batches, a 0.4% total-spectrum relative-error target and a strict three-billion-primary cap. This differed from the adaptive campaign's required-window criterion. The first production wave recorded 199 completed tasks and one cancelled task; a separate completed pilot brought the successful case total to 200. [6,7]

A comparison of 699 matched batches across 199 cases covered 174.75 billion primaries per system. Roihu achieved approximately 10,200 primaries per configured worker-second, compared with 2,508 on management: a 4.07-fold ratio. This described native transport under the tested layouts, excluding queue waiting and Python processing. It did not establish an equivalent physical-core or whole-workflow speedup. [7]

<!-- page-break -->

# 7 Solution

The final solution connected configuration, Geant4 transport, validated result storage and detector-response processing. The interface carried experiment settings through Python models and controlled compilation, execution and results. Distributed execution used independent outputs and seeds, rebased event identifiers and published complete results only after checks. [1–3]

Pilot tools and adaptive budgeting assigned measured effort within limits while retaining weak cases and their labels. Resumable batches, frozen inputs, checksums and explicit quality flags made campaign results easier to audit. The separate Roihu workflow added deployment procedures, measured worker settings and a strict production cap. Documentation explained the operating environment, failures, repairs and remaining limitations. [4–7]

The solution still required scientific review. Geometry concerns, overlapping spectral lines and unresolved cases needed investigation. Absolute intensities and physical detector response required experimental calibration. Operational completion and numerical precision therefore remained separate output fields.

# 8 Summary

The project improved an existing XRF platform across its interface, Python configuration, C++ backend, cluster execution and detector-response stages. Deployment faults were repaired, result integrity was strengthened and computational requirements were investigated through testing and campaigns.

The adaptive campaign completed 221 cases with 23.49% fewer primary histories than the fixed-count reference. Seventy-one cases met the required target, while 150 reached their cap. The matched Roihu comparison measured 4.07 times the native throughput per configured worker-second. These results supported improved reliability and resource use, while geometry review, capped cases and experimental calibration remained necessary.

# References

1. [RoboAI XRF Streamlit frontend: workflow and session behaviour](../../python_code/roboai_xrf_frontend/README.md).
2. [Cluster implementation and operations](../CLUSTER_IMPLEMENTATION.md).
3. [Geant4, frontend and detector-response validation](../GEANT4_REVIEW.md).
4. [Adaptive campaign explanation and results](../adaptive_campaign_explained.md).
5. [Photon-budget prediction and limitations](../photon_budgets.md).
6. [Roihu deployment, benchmarks and campaign operations](../roihu_campaign.md).
7. [Matched Roihu and management performance comparison](../roihu_cpu_comparison.md).
8. [Detector response and noise](../detector_noise.md).
