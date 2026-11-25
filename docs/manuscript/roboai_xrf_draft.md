# RoboAI XRF manuscript draft for Atomic Spectroscopy

**Working title:** RoboAI XRF: A Python library and graphical interface for Geant4-based X-ray fluorescence simulation

**Authors and affiliations:** To be confirmed.

**Draft status:** The software description is based on the current implementation. Experimental methods and results remain to be completed using evidence suitable for publication. Public web deployment and a PyPI release are planned.

# Abstract

Computational modelling of X-ray fluorescence (XRF) requires a consistent description of the excitation source, sample, instrument geometry and detector response. This work presents RoboAI XRF, a software framework that combines a Python configuration library with a Streamlit graphical interface and a Geant4 particle-transport backend. Both user interfaces construct a common experiment model, from which the software generates the configuration and execution macros used by Geant4. The workflow includes X-ray tube spectrum generation with SpekPy, configurable materials and instrument components, ROOT event storage, and subsequent modelling of exposure, energy resolution and pulse pile-up. Distributed execution is supported through Slurm, with separate outputs for simulation shards and checks before publishing merged results. The framework connects interactive configuration and scripted studies through the same simulation controller. [Insert the principal quantitative validation result and its uncertainty after analysis of a dataset suitable for publication.] RoboAI XRF provides a common workflow for configuring XRF simulations and examining how experimental settings affect predicted spectra.

**Keywords:** X-ray fluorescence; Monte Carlo simulation; Geant4; Python; graphical interface; detector response.

# Introduction

An X-ray fluorescence (XRF) spectrum reflects the combined effects of excitation, sample composition, photon transport and detector response. Changing source filtration, sample thickness or detector position can alter both characteristic emission and the scattered background. A simulation of an experimental arrangement must therefore describe the components that generate, attenuate and detect the radiation. Distinguishing these contributions is useful when interpreting spectra and investigating alternative measurement geometries. [Add an appropriate general XRF reference.]

Monte Carlo methods describe radiation transport by sampling particle histories through a specified material and geometry model. Geant4 provides a general toolkit for this purpose, allowing an application to define its geometry, particle source, physics processes and scoring procedures. [Geant4 reference and project documentation](https://github.com/Geant4/geant4/blob/master/README.rst). Dedicated XRF simulation software also provides established approaches: XMI-MSIM, for example, combines Monte Carlo modelling of energy-dispersive XRF with a graphical interface. [XMI-MSIM software record](https://zenodo.org/records/12381). These existing tools form the context for evaluating the contribution of RoboAI XRF; the presence of a graphical interface alone does not establish a new simulation method.

In a workflow that combines a graphical application, a Python library and a compiled transport engine, the experimental description must remain consistent across several representations. A user may define an arrangement interactively, reproduce it in a script and subsequently distribute its simulation across several computing nodes. Each transition must preserve the physical inputs, source normalisation and interpretation of detector output. The resulting transport response must then be related to a specified exposure and detector model before comparison with an acquired spectrum.

RoboAI XRF addresses these workflow requirements by connecting a Python experiment model, a Streamlit interface and a Geant4 backend through a common simulation controller. The library provides programmatic access to the experimental configuration, while the interface exposes the corresponding configuration and analysis steps. This paper describes the architecture, source and detector models, and distributed execution procedure. Its evaluation will distinguish software consistency, numerical precision and experimental agreement, since each addresses a different question about the predicted spectra.

# Software and methods

## Shared configuration and simulation controller

The Python library, roboaixrf, represents the experiment using Pydantic models. The configuration includes the world volume, sample, X-ray tube, detector and physics settings. Materials and supporting components describe features such as windows, filters, housing, masks and collimators. Validation checks the presence of required components and constraints implemented by the corresponding models before the experiment is passed to the simulation controller.

The Streamlit application converts interface state into these Python objects through a configuration builder. Users can define materials and geometry, configure the tube and detector, select physics settings, execute a simulation and inspect the resulting spectrum. Configuration import and export allow settings to be retained between sessions. Changes to relevant experiment inputs invalidate the compiled simulation state so that a subsequent run requires an updated configuration.

The RoboAiXrfSimulation controller separates configuration preparation, particle transport and detector-response processing. The compile() method prepares the source representation and writes config.json. The run() and start_run() methods initiate quantitative transport using an execution macro, run.mac. The detector_noise() method subsequently processes the stored response for a specified acquisition. Here, compilation refers to preparing the experiment configuration; building the C++ Geant4 executable is a separate installation step.

## Excitation spectrum and exposure normalisation

For supported tube configurations, the software uses SpekPy to calculate the excitation spectrum from tube potential, target material, anode angle and filtration. SpekPy is an existing Python toolkit for X-ray tube spectrum calculations. [SpekPy documentation and citation instructions](https://pypi.org/project/spekpy/). RoboAI XRF also provides a configuration route for an externally supplied spectrum; its physical normalisation must be documented separately from that of a SpekPy-generated source.

The SpekPy source is prepared at a reference exposure of 1 mAs. The number of Monte Carlo primary histories controls sampling precision, while tube current and acquisition duration determine the requested physical exposure. For a tube current I in mA and acquisition duration t in s, the exposure is I × t in mAs. The calculated fluence at the virtual collimator is multiplied by its area to obtain the corresponding incident photon number. Distances and areas are converted consistently between the geometry representation and the fluence calculation.

Source filtration represented within SpekPy and components explicitly transported in Geant4 must be documented individually for each reported configuration. The same physical attenuator must not be counted twice. Absolute intensity comparisons additionally require an adequate description of tube output, aperture and geometry; exposure scaling alone does not establish absolute calibration.

## Particle transport and detector scoring

The C++ backend constructs the configured geometry and executes particle transport in Geant4. The configuration exposes atomic-relaxation settings, production cuts and variance-reduction options, including interaction biasing and secondary splitting. A reported experiment must specify the selected physics settings and datasets, rather than relying on undocumented defaults. The source-code version, executable build and Geant4 version must also be fixed for the reported results.

The sensitive detector accumulates positive energy deposits by event and root track identifier. ROOT output stores the event identifier, root identifier, deposited energy and statistical weight. The Python reduction groups weighted detector contributions by original primary history when estimating channel yields and their standard errors. Histories with no recorded detections remain represented in the total primary-history count. This grouping accounts for contributions within a shared primary history when estimating Monte Carlo precision.

The current scoring approach retains the weight at the first positive energy deposit for each root. Its interpretation requires a consistent contributing weight within that root. Configurations in which a contributing root changes weight require an additional scoring assessment. Agreement of a weighted total with an unweighted calculation in a limited test does not establish the validity of every biasing configuration.

## Detector response and spectral processing

The response pipeline converts the simulated detector yield into a spectrum for a requested acquisition. It samples photon arrival times from an exponential inter-arrival distribution and samples energies from the simulated response. Pulses arriving within the configured pile-up window relative to the start of an active pulse are combined by adding their energies. The active pulse is carried across processing chunks and retained when processing ends.

Energy broadening combines an electronic-noise term with a Fano contribution. With energies expressed in eV, the implemented variance is:

```math
\sigma^2(E)=\sigma_{\mathrm{el}}^2+F\varepsilon E,
\qquad
\sigma_{\mathrm{el}}^2=\left(\frac{\mathrm{FWHM}_0}{2.35482}\right)^2-F\varepsilon E_0.
```

Here, F is the Fano factor, ε is the electron–hole pair creation energy, and FWHM₀ is the specified resolution at reference energy E₀. The model rejects a negative inferred electronic-noise variance. Gain, offset and channel count define the final energy axis.

The pipeline accepts an explicit random seed for the arrival, pile-up and broadening stages. Reproducible processing therefore requires recording this seed as well as the transport seeds. If the internally sampled duration is shorter than the requested live time, the returned spectrum is scaled to the requested duration. Such scaling retains the fluctuations of the sampled duration. For an experimental counting-statistics comparison, the sampled duration should equal the acquisition duration.

The pile-up window is a simplified pulse model. It does not by itself describe all instrument-specific effects of pulse shaping, dead time, rejection logic or incomplete charge collection. Any fitted response parameters and omitted effects must be identified when comparing with measurements.

## Distributed execution and output integrity

Quantitative runs can be divided into independent chunks submitted through Slurm. Each chunk has a separate output directory, primary count, random seeds and execution macro. The controller limits the number of concurrent allocations and monitors completion. This permits a completed allocation to receive another pending chunk while other chunks continue.

A shard writes its success marker only after the Geant4 process exits successfully and its ROOT output exists. The merger accepts success-marked shards and offsets their local event identifiers into a common event range. A result is published to the interface only after the complete merge succeeds. This prevents an interrupted distributed run from appearing as a complete quantitative response.

Performance evaluation should record primary histories, worker counts, node specifications, transport time and complete workflow time. Queue waiting, initialisation, merging and response processing should be reported separately when comparing execution strategies.

## Geometry inspection and reproducibility

A browser geometry viewer supports inspection of the simulated arrangement and exported tracks. Visualisation runs are distinct from the quantitative response used for detector processing. This distinction allows users to inspect a geometry without treating a small visualisation sample as a completed quantitative simulation.

A reproducible study requires the configuration, execution macros, primary counts, transport and detector-response seeds, software versions and physical datasets. The Python and graphical routes share a model and controller, but their equivalence should be demonstrated using exported configurations and numerical comparisons. Identical floating-point output is not required when execution settings change the allocation of random histories; agreement should instead be assessed using appropriate Monte Carlo uncertainty.

# Experimental validation

**Protocol to complete before reporting experimental results.** Experimental comparisons will use a dataset suitable for publication. The description must contain enough information to interpret the comparison without disclosing restricted information. No dataset provenance, company involvement or validation outcome is asserted in this draft.

## Samples and measurement conditions

[Describe the reportable sample composition or reference material, uncertainty in reference values where applicable, sample dimensions and preparation. Specify the instrument characteristics needed to interpret the spectrum: excitation potential and current, target material, filtration, source–sample–detector geometry, detector material and active dimensions, window, energy calibration, acquisition duration and available dead-time information. Identify which quantities were measured, supplied, assumed or fitted. If these details cannot be reported, reconsider the scope of the corresponding validation claim.]

## Calibration and comparison procedure

The comparison protocol should separate response calibration from evaluation. Parameters such as gain, offset, resolution and any empirical intensity factor must be determined from designated calibration information. Evaluation spectra must then be processed with these parameters fixed. Where available, measurements under a second condition or of a second sample should test transfer beyond the calibration condition.

Measured and predicted spectra should be placed on a common energy axis. Comparisons should include characteristic-line positions, peak widths, net peak areas and selected background regions. Energy windows and the background-estimation procedure should be specified before interpreting the results. Absolute count comparisons must retain exposure normalisation. Any additional scale factor must be reported, and agreement after area normalisation should be interpreted as spectral-shape agreement.

For peak j, report the difference between simulated and measured net areas relative to the measured area when that area is adequately resolved. Include uncertainties from counting, background subtraction and Monte Carlo sampling. Model-parameter uncertainty should be assessed separately where it materially affects the comparison. A single correlation coefficient is insufficient to characterise energy calibration, intensity accuracy and background agreement.

# Results and discussion

## Agreement between graphical and Python workflows

[Insert a paired configuration example created through both routes. Compare the exported physical settings, source spectrum and transport inputs. Report the numerical comparison with its uncertainty and identify any differences caused by random sampling.]

## Experimental spectral comparison

[Insert only reportable experimental spectra and derived quantities. Present measured and predicted spectra with a residual panel, then compare selected line positions, widths and net areas. State which parameters were fixed, fitted or independently measured. Do not describe the software as experimentally validated until the analysis supports a defined claim.]

## Computational performance

[Insert measurements for the configuration and software version used in this paper. Report transport throughput and complete workflow time, with workload, worker count, hardware and repetitions. Separate local and distributed execution and identify excluded overheads. Historical campaign timings require verification against their original records before inclusion.]

## Scope and limitations

The framework separates experiment configuration, transport and detector-response processing, allowing the same stored transport output to support different response settings. This separation does not remove uncertainty in the physical inputs. Tube output, geometry, sample composition and detector parameters can each influence agreement with experiment.

Monte Carlo precision describes uncertainty from finite sampling under the selected model. It does not quantify all errors in atomic data, geometry or instrument response. Likewise, software checks on event merging and exposure scaling establish consistency of the workflow, rather than experimental accuracy. The final discussion should identify which discrepancies are explained by numerical uncertainty and which indicate a limitation of the model or its inputs.

# Conclusions

RoboAI XRF connects a Python experiment model and a Streamlit graphical interface to Geant4 transport, distributed execution and subsequent detector-response processing. The shared configuration route supports interactive experiment definition and scripted simulation studies. Explicit exposure scaling, event-based reduction and checks on distributed output make the interpretation of the generated spectrum part of the software workflow.

[Complete the conclusion with the main quantitative finding, the experimental conditions over which it holds, and the principal remaining limitation. Avoid claims of superior accuracy, speed or ease of use without a corresponding comparison.]

# Software and data availability

The current development checkout imports roboaixrf from the repository. A public PyPI distribution and hosted web service are planned. [Insert the final software version, repository URL, licence and archival identifier when available. Specify the availability of configurations and reportable validation data, and provide a reproducible example that can be redistributed. Do not describe the package or public service as released before that release exists.]

# Declarations

[Confirm author order, affiliations, corresponding author, contributions, funding, acknowledgements and competing interests. Do not imply endorsement by an organisation without an agreed basis. Add any disclosure required by the journal concerning assistance with manuscript preparation.]

# Figures and tables

1. Workflow connecting the Python library and UI to configuration, transport, ROOT output and detector response.

2. Representative instrument geometry alongside the corresponding UI controls.

3. Source spectrum, deposited-energy response and processed spectrum for a reproducible example.

4. Measured and predicted spectra with residuals, using a dataset suitable for publication.

5. Runtime and throughput for explicitly defined workloads.

Table 1 should list the experimental and simulation inputs with units and provenance. Table 2 should report peak comparisons and uncertainties. Table 3 should state the execution environment and timing definitions.

# References to develop

1. S. Agostinelli et al., Geant4—a simulation toolkit, Nucl. Instrum. Methods Phys. Res. A, 2003, 506, 250–303. [Geant4 project citation guidance](https://github.com/Geant4/geant4/blob/master/README.rst).

2. G. Poludniowski, A. Omar, R. Bujila and P. Andreo, Technical Note: SpekPy v2.0—a software toolkit for modeling X-ray tube spectra, 2021. [Publisher DOI](https://doi.org/10.1002/mp.14945). Complete the volume and page details from the publisher record.

3. T. Schoonjans et al., XMI-MSIM 5.0, software record, 2014. [Zenodo record](https://zenodo.org/records/12381). Add the primary algorithm paper identified by this record when completing the literature review.

Add primary references for general XRF modelling, the Geant4 physics models and atomic datasets actually selected, and the detector model. Complete a comparison with existing XRF simulation packages before making a novelty claim.

# Author working notes

**Journal positioning.** Atomic Spectroscopy includes XRF and methodology development within its scope. [Journal overview](https://www.at-spectrosc.com/as/site/menus/20200506092136001). The proposed contribution is the shared configuration, execution and response workflow, supported by a defined evaluation.

**Submission preparation.** The current guidance requests single-column, double-spaced text, SI units, separate figures and a graphical abstract. Apply the journal template when preparing the submission files. [Author guidelines](https://www.at-spectrosc.com/as/site/menus/20200506091044001), [submission template](https://www.at-spectrosc.com/as/site/menus/20200506091056001).

**Next drafting work.** Confirm the scientific scope and author list, complete the comparison with existing packages, choose a reproducible demonstration configuration, and establish which validation evidence can be published. If existing measurement data cannot be reported, develop an independent comparison using measurements or reference data that can be shared.