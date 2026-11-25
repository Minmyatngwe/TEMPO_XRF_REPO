"""Generate candidate XRF parameters. Run: python sampling_parameter.py.
Requires numpy, pandas, scipy, xraylib, spekpy and numba.
N counts candidate base geometries. Each accepted geometry now gives exactly ONE
simulation row: fixed reference density + a bulk thickness calculated from the
composition, the filtered tube spectrum and the viewing geometry.
Transmission >7% and any accessible shell are preliminary screening rules,
not guarantees of detectable peaks or collision-free Geant4 geometry.
The calculated thickness is a starting value for an ideal flat, laterally
infinite slab (primary fluorescence only); validate representative cases in Geant4.
"""
import re
from functools import lru_cache

import pandas as pd
import xraylib
from scipy.stats import qmc
import numpy as np
import json
from numba import njit
import spekpy
## fix parameter
TUBE_SOURCE_TO_EXIST_MM=10
PHOTONS_THREADSHOLD=0.07

DEFAULT_ELEMENTS = tuple("""
H He Li Be B C N O F Ne
Na Mg Al Si P S Cl Ar
K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr
Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe
Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu
Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn
Fr Ra Ac Th Pa U
""".split())
SHAPES = ('circle', 'box')
# NOTE: sample_thickness_mm is no longer sampled; it is calculated per composition.
RANGES=(
    ("tube_kV",20,70,False),
    ("anode_angle_deg",10,20,False),
    ("focal_spot_diameter_mm",0.01,0.07,False),
    ("tube_focal_to_sample_mm",11,150,False),
    ("tube_to_collimator_mm",0.5,140,False),
    ("tube_window_thickness_mm",0.1,2,True),
    ("collimator_radius_mm",0.1,1,True),
    ("tube_filter_thickness_mm",0,2,False),
    ("tube_azimuth_deg",35,75,False),
    ("tube_elevation_deg",30,150,False),
    ("detector_radius_mm",1,5,False),
    ("detector_thickness_mm",0.5,3,True),
    ("detector_to_sample_mm",5,50 ,False),
    ("detector_azimuth_deg",35,75,False),
    ("detector_elevation_deg",30,150,False),
    ("detector_window_thickness_mm",0.1,2,True),
    ("housing_aperture_radius_mm",1,4,False)
)
N=20000
shard_size=1000
TUBE_WINDOW_MAT="G4_Be"
TUBE_FILTER_MATERIALS = ( "Al", "Ti", "Cu")
DETECTOR_WINDOW_MATERIALS=("G4_Be","G4_Al")
MAJOR_ELEMENTS=5
MINOR_ELEMENTS=5
TRACE_ELEMENTS=5
PURE_PROBABILITY=0.1
NO_FILTER_PROBABILITY = 0.1
SEED=42
RNG=np.random.default_rng(seed=SEED)
MINOR_RANGES=(0.01,0.1)
FILE_PATH="./final_sampling_parameters_fixed_density.csv"
TRACE_RANGES=(0.001,0.01)       
MINIMUM_MAJOR=0.1
FOCAL_SPOT_TO_TUBE_EXIT=10
## housing rule from BuildHousing(): aperture_radius <= detector_radius + detector_clearance
## (the C++ throws InvalidCircularAperture otherwise). Clearance is fixed in the Geant4
## config, NOT in this CSV -> keep this value identical to it.
HOUSING_DETECTOR_CLEARANCE_MM = 2.0
APERTURE_MARGIN_MM = 0.05
## bulk-thickness settings
REFERENCE_DENSITY_G_CM3 = 5.0        # fixed for every composition
PURE_USES_ELEMENT_DENSITY = False    # True -> pure samples keep their natural density
BULK_MISSING_FRACTION = 1e-3         # 0.1 %: allowed missing fraction of ideal bulk signal
HOUSING_WALL_MATERIALS = (
    "G4_Ni",
    "G4_Al",
    "G4_STAINLESS-STEEL",
)
CAVITY_WALL_MATERIALS = (
    "G4_Al",
    "G4_Ti",
    "G4_Cu",
)
shells = {
    "K": [xraylib.K_SHELL],
    "L": [
        xraylib.L1_SHELL,
        xraylib.L2_SHELL,
        xraylib.L3_SHELL,
    ],
    "M": [
        xraylib.M1_SHELL,
        xraylib.M2_SHELL,
        xraylib.M3_SHELL,
        xraylib.M4_SHELL,
        xraylib.M5_SHELL,
    ],
    "N": [
        xraylib.N1_SHELL,
        xraylib.N2_SHELL,
        xraylib.N3_SHELL,
        xraylib.N4_SHELL,
        xraylib.N5_SHELL,
        xraylib.N6_SHELL,
        xraylib.N7_SHELL,
    ],
    "O": [
        xraylib.O1_SHELL,
        xraylib.O2_SHELL,
        xraylib.O3_SHELL,
        xraylib.O4_SHELL,
        xraylib.O5_SHELL,
        xraylib.O6_SHELL,
        xraylib.O7_SHELL,
    ],
    "P": [
        xraylib.P1_SHELL,
        xraylib.P2_SHELL,
        xraylib.P3_SHELL,
        xraylib.P4_SHELL,
        xraylib.P5_SHELL,
    ],
}
def spectrum_at_sample(voltage,anode_angle,window_mat,window_thickness,filter_mat,filter_thickness,source_to_sample):
    """Return (transmitted_fraction, energies_keV, relative_flux) at the sample.

    The same filtered SpekPy spectrum is used for the transmission screen and for
    the bulk-thickness calculation, so both see exactly the same tube output.
    """
    source_to_sample=float(source_to_sample)
    air_path_mm=source_to_sample-TUBE_SOURCE_TO_EXIST_MM
    spectrum=spekpy.Spek(
        kvp=voltage,
        th=anode_angle,
        targ="W",
        physics="kqp"
    )
    before=spectrum.get_flu(z=source_to_sample/10)
    spectrum.filter(window_mat.removeprefix("G4_"),float(window_thickness))
    if pd.notna(filter_mat):
        spectrum.filter(filter_mat.removeprefix("G4_"),float(filter_thickness))
    spectrum.filter("Air",air_path_mm)
    at_sample=spectrum.get_flu(z=source_to_sample/10)
    if not np.isfinite(before) or before <= 0:
        raise ValueError("Invalid unfiltered fluence from SpekPy.")
    if not np.isfinite(at_sample) or at_sample < 0:
        raise ValueError("Invalid filtered fluence from SpekPy.")
    energies, flux = spectrum.get_spectrum(edges=False)
    return float(at_sample / before), np.asarray(energies, float), np.asarray(flux, float)
def enough_energy_on_shell(element_concentrations,voltage):
    """Weak screen: ANY accessible shell in ANY element; not detectability."""
    for element,fraction in element_concentrations.items():
        element=element.removeprefix("G4_")
        z=xraylib.SymbolToAtomicNumber(element)
        for shell in shells:
            current_shell=shells[shell]
            for cs in current_shell:
                try:
                    edge_energy=xraylib.EdgeEnergy(z,cs)
                except ValueError:
                    continue
                if 0 < edge_energy < voltage:
                    return True 
    return False 
## Dynamic bulk thickness
_LINE_NAME_RE = re.compile(r"^([KLMNOP]\d?)([KLMNOPQ]\d?)_LINE$")

def _build_line_catalogue():
    """Map every individual xraylib transition (e.g. KL3_LINE) to its emitting shell."""
    catalogue = {}
    for name in dir(xraylib):
        match = _LINE_NAME_RE.match(name)
        if not match:
            continue
        upper = getattr(xraylib, match.group(1) + "_SHELL", None)
        lower = getattr(xraylib, match.group(2) + "_SHELL", None)
        if upper is None or lower is None:   # skips aliases such as KA_LINE / LB_LINE
            continue
        catalogue[getattr(xraylib, name)] = upper   # keyed by value -> no duplicates
    return catalogue

LINE_TO_SHELL = _build_line_catalogue()

@lru_cache(maxsize=None)
def element_lines(z):
    """Cached (edge_keV, line_keV) for EVERY xraylib line of element z (no weight filter)."""
    lines = []
    for line, shell in LINE_TO_SHELL.items():
        try:
            edge = xraylib.EdgeEnergy(z, shell)
            energy = xraylib.LineEnergy(z, line)
        except ValueError:
            continue
        if edge > 0 and energy > 0:
            lines.append((float(edge), float(energy)))
    return tuple(lines)

@lru_cache(maxsize=500_000)
def _cs_total(z, energy_kev):
    try:
        return xraylib.CS_Total(z, energy_kev)
    except ValueError:      # energy outside xraylib's tabulated range
        return float("nan")

def mixture_attenuation(composition, energy_kev):
    """Mass attenuation coefficient of the mixture in cm^2/g (mass-fraction weighted)."""
    energies = np.atleast_1d(np.asarray(energy_kev, dtype=float))
    total = np.zeros(len(energies))
    for element, fraction in composition.items():
        z = xraylib.SymbolToAtomicNumber(element.removeprefix("G4_"))
        total += fraction * np.array([_cs_total(z, float(e)) for e in energies])
    return total

def surface_cosine(azimuth_deg, elevation_deg):
    """|cos| of the angle between a ray and the sample normal (the +z axis).

    Same convention as calculate_position(): z = d*sin(elevation)*sin(azimuth)
    and as sample_radius_calculate(). The elevation angle itself is NOT the
    angle to the normal.
    """
    cosine = abs(np.sin(np.radians(elevation_deg)) * np.sin(np.radians(azimuth_deg)))
    if cosine < 1e-6:
        raise ValueError("Ray is parallel to the sample surface.")
    return float(cosine)

def calculate_bulk_thickness_mm(composition, density_g_cm3, tube_energies_kev, tube_flux,
                                cos_in, cos_out, missing_fraction=BULK_MISSING_FRACTION):
    """Thickness (mm) that captures (1 - missing_fraction) of the ideal bulk
    primary-fluorescence signal, for the worst-case (line, excitation energy) pair.

    t_mm = 10 * ln(1/missing_fraction) / (rho * A),  A = mu(E)/cos_in + mu(E_f)/cos_out
    The largest t comes from the smallest A, so for each line the least-absorbed
    excitation energy above its edge is used. Returns None if no line can be excited.
    """
    tube_energies_kev = np.asarray(tube_energies_kev, float)
    tube_flux = np.asarray(tube_flux, float)
    if tube_flux.size == 0 or not np.isfinite(tube_flux.max()) or tube_flux.max() <= 0:
        return None
    energies = tube_energies_kev[tube_flux > 0]   # every energy the tube actually emits
    mu_in = mixture_attenuation(composition, energies)
    ok = np.isfinite(mu_in)                       # drop energies without tabulated data
    energies, mu_in = energies[ok], mu_in[ok]
    prefactor = 10.0 * np.log(1.0 / missing_fraction)   # 10 converts cm -> mm
    best = None
    for element in composition:
        z = xraylib.SymbolToAtomicNumber(element.removeprefix("G4_"))
        for edge, line_energy in element_lines(z):
            excited = energies > edge
            if not excited.any():
                continue
            mu_out = mixture_attenuation(composition, line_energy)[0]
            if not np.isfinite(mu_out):
                continue      # line energy outside tabulated range; cannot be evaluated
            a = mu_in[excited] / cos_in + mu_out / cos_out
            k = int(np.argmin(a))
            thickness = prefactor / (density_g_cm3 * a[k])
            if best is None or thickness > best["thickness_mm"]:
                best = {
                    "thickness_mm": float(thickness),
                    "element": element.removeprefix("G4_"),
                    "line_kev": line_energy,
                    "excitation_kev": float(energies[excited][k]),
                }
    return best
def pure_sample(rng=RNG):
    rand=rng.uniform()
    if rand<=PURE_PROBABILITY:
        return True
    else:
        return False
def sample_number_of_elements(rng=RNG):
    global MAJOR_ELEMENTS,MINOR_ELEMENTS,TRACE_ELEMENTS
    num_major=rng.choice(np.arange(1,MAJOR_ELEMENTS+1))
    num_minor=rng.choice(np.arange(1,MINOR_ELEMENTS+1))
    num_trace=rng.choice(np.arange(0,TRACE_ELEMENTS+1))
    return num_major,num_minor,num_trace
def sample_elements(num_major,num_minor=0,num_trace=0,rng=RNG):
    global MAJOR_ELEMENTS,MINOR_ELEMENTS,TRACE_ELEMENTS
    total_numbers_of_elements=num_major+num_minor+num_trace
    selected_element={}
    if num_minor==0 and num_trace==0:
        selected_element["major_elements"]=["G4_"+rng.choice(DEFAULT_ELEMENTS[11:])]
    else:
        sample_elements=rng.choice(DEFAULT_ELEMENTS,size=total_numbers_of_elements,replace=False)
        selected_element["major_elements"]=sample_elements[:num_major].tolist()
        selected_element["minor_elements"]=sample_elements[num_major:num_major+num_minor].tolist()
        selected_element["trace_elements"]=sample_elements[num_major+num_minor:num_major+num_minor+num_trace].tolist()
    count=0
    for key,value in selected_element.items():
        for i in value:
            count+=1
    if count!=total_numbers_of_elements:
        raise ValueError(f"Element count mismatch: expected {total_numbers_of_elements} elements, but found {count} elements.")
    return selected_element
def select_concentration(ranges,is_log=True,rng=RNG):
    lower=ranges[0]
    upper=ranges[1]
    if is_log:
        lower=np.log(lower)
        upper=np.log(upper)
    rand=rng.uniform(lower,upper)
    if is_log:
        rand=np.exp(rand)
    return float(rand)
def sample_element_concentration(selected_elements,rng=RNG):
    global MINOR_RANGES,TRACE_RANGES,MINIMUM_MAJOR
    element_compositions={}
    total_composition=0
    for i in selected_elements["trace_elements"]:
        rand=select_concentration(TRACE_RANGES,is_log=True,rng=rng)
        element_compositions[i]=rand
        total_composition+=rand
    for j in selected_elements["minor_elements"]:
        rand=select_concentration(MINOR_RANGES,is_log=True,rng=rng)
        element_compositions[j]=rand 
        total_composition+=rand 
    left_over_portion=1-total_composition
    num_major_elements=len(selected_elements['major_elements'])
    if left_over_portion<num_major_elements*MINIMUM_MAJOR:
        return False
    major_rand=rng.dirichlet(np.ones(num_major_elements))
    major_con=MINIMUM_MAJOR+(left_over_portion-num_major_elements*MINIMUM_MAJOR)*major_rand
    for j,i in enumerate(selected_elements['major_elements']):
        element_compositions[i]=float(major_con[j])
    total=0
    for key,value in element_compositions.items():
        total+=value 
    if not np.isclose(total,1.0):
        raise ValueError(f"Element concentration total should be 1 but got {total}")
    return element_compositions
def get_density(element_concentrations):
    """One fixed reference density for every sample (no density variants)."""
    if PURE_USES_ELEMENT_DENSITY and len(element_concentrations) == 1:
        element = next(iter(element_concentrations)).removeprefix("G4_")
        return float(xraylib.ElementDensity(xraylib.SymbolToAtomicNumber(element)))
    return REFERENCE_DENSITY_G_CM3
def sample_parameters(ranges, n, seed=42):
    sampler = qmc.LatinHypercube(d=len(ranges), seed=seed)
    samples = sampler.random(n=n)
    parameters = {}
    for column, (name, lower, upper, is_log) in enumerate(ranges):
        u = samples[:, column]
        if is_log:
            if lower <= 0 or upper <= 0:
                raise ValueError(f"{name}: log bounds must be positive")
            values = np.exp(
                np.log(lower) + u * (np.log(upper) - np.log(lower))
            )
        else:
            values = lower + u * (upper - lower)
        parameters[name] = values
    return pd.DataFrame(parameters)    
def validate_parameters(parameters):
    updated_parameters=parameters[parameters["tube_to_collimator_mm"]+FOCAL_SPOT_TO_TUBE_EXIT<parameters["tube_focal_to_sample_mm"]]
    aperture_fits = (
        updated_parameters["housing_aperture_radius_mm"]
        <= updated_parameters["detector_radius_mm"] + HOUSING_DETECTOR_CLEARANCE_MM - APERTURE_MARGIN_MM
    )
    print(f"Dropped for housing aperture > cavity: {(~aperture_fits).sum():,}")
    return updated_parameters[aperture_fits].copy()
def choose_filter(thickness, rng=RNG):
    if rng.random() < NO_FILTER_PROBABILITY:
        return None
    return str(rng.choice(TUBE_FILTER_MATERIALS))
def sample_radius_calculate(row):
    source_to_collimator = row["tube_to_collimator_mm"] + FOCAL_SPOT_TO_TUBE_EXIT
    source_to_sample = row["tube_focal_to_sample_mm"]
    if source_to_collimator >= source_to_sample:
        print("source_to_collimator",source_to_collimator)
        print('source_to_sample',source_to_sample)
        raise ValueError("Collimator must be before the sample.")
    beam_radius = (
        row["collimator_radius_mm"]
        * source_to_sample
        / source_to_collimator
    )
    elevation = np.radians(row["tube_elevation_deg"])
    azimuth = np.radians(row["tube_azimuth_deg"])
    cos_incidence = abs(np.sin(elevation) * np.sin(azimuth))
    if cos_incidence < 1e-6:
        raise ValueError("Beam is parallel to the sample face.")
    footprint_radius = beam_radius / cos_incidence
    return footprint_radius + 1.0  ,beam_radius 
@njit(cache=True)
def calculate_position(distance, azimuth_deg, elevation_deg):
    azimuth = np.deg2rad(azimuth_deg)
    elevation = np.deg2rad(elevation_deg)
    return np.array([
        distance * np.sin(elevation) * np.cos(azimuth),
        distance * np.cos(elevation),
        distance * np.sin(elevation) * np.sin(azimuth),
    ])
@njit(cache=True)
def detector_overlaps_beam(row, detector_radius_mm, margin_mm, focal_to_exit):
    source = calculate_position(
        row[0],
        row[1],
        row[2],
    )
    detector = calculate_position(
        row[3],
        row[4],
        row[5],
    )
    source_to_sample = np.linalg.norm(source)
    source_to_collimator = row[6] + focal_to_exit
    if not 0 < source_to_collimator < source_to_sample:
        raise ValueError("Collimator must be between source and sample.")
    beam_direction = -source / source_to_sample
    source_to_detector = detector - source
    along = np.dot(source_to_detector, beam_direction)
    sideways_vector = source_to_detector - along * beam_direction
    sideways = np.linalg.norm(sideways_vector)
    radius = detector_radius_mm + margin_mm
    if along + radius < source_to_collimator:
        return False
    if along - radius > source_to_sample:
        return False
    slope = row[7] / source_to_collimator
    beam_radius_here = along * slope
    overlap_limit = (
        beam_radius_here
        + radius * np.sqrt(1.0 + slope**2)
    )
    return sideways <= overlap_limit

@njit(cache=True)
def geometry_keep_mask(values, focal_to_exit, margin_mm):
    # Compile the numerical loop; pandas stays outside this function.
    keep = np.empty(len(values), dtype=np.bool_)
    for i in range(len(values)):
        keep[i] = not detector_overlaps_beam(
            values[i], values[i, 8], margin_mm, focal_to_exit
        )
    return keep

GEOMETRY_COLUMNS = ['tube_focal_to_sample_mm', 'tube_azimuth_deg', 'tube_elevation_deg', 'detector_to_sample_mm', 'detector_azimuth_deg', 'detector_elevation_deg', 'tube_to_collimator_mm', 'collimator_radius_mm', 'detector_radius_mm']

def main():
    parameters=sample_parameters(ranges=RANGES,n=N,seed=SEED)
    parameters["tube_window_material"]=TUBE_WINDOW_MAT
    parameters["tube_filter_material"]=parameters["tube_filter_thickness_mm"].map(choose_filter)
    parameters.loc[parameters["tube_filter_material"].isna(),"tube_filter_thickness_mm"] = 0.0
    parameters["detector_window_material"]=RNG.choice(DETECTOR_WINDOW_MATERIALS,size=parameters.shape[0])
    validated_parameters=validate_parameters(parameters=parameters)
    validated_parameters["housing_wall_material"] = RNG.choice(
        HOUSING_WALL_MATERIALS,
        size=len(validated_parameters),
    )
    validated_parameters["cavity_wall_material"] = RNG.choice(
        CAVITY_WALL_MATERIALS,
        size=len(validated_parameters),
    )
    simulation_rows = []
    simulation_id=0
    skipped_no_thickness=0
    geometry_values = np.ascontiguousarray(
        validated_parameters[GEOMETRY_COLUMNS].to_numpy(dtype=np.float64)
    )
    keep = geometry_keep_mask(geometry_values, FOCAL_SPOT_TO_TUBE_EXIT, 0.01)
    validated_parameters = validated_parameters.loc[keep].copy()
    print(f"Geometry candidates retained: {len(validated_parameters):,}")
    for index, row in validated_parameters.iterrows():
        radius,beam_radius = sample_radius_calculate(row)
        pure = pure_sample()
        if pure:
            selected_elements = sample_elements(num_major=1)
            element_concentrations = {
                selected_elements["major_elements"][0]: 1.0
            }
        else:
            num_major, num_minor, num_trace = sample_number_of_elements()
            selected_elements = sample_elements(
                num_major=num_major,
                num_minor=num_minor,
                num_trace=num_trace,
            )
            element_concentrations = sample_element_concentration(
                selected_elements=selected_elements
            )
            if not element_concentrations:
                continue
        if not enough_energy_on_shell(element_concentrations,row["tube_kV"]):
            continue 
        transmitted, tube_energies, tube_flux = spectrum_at_sample(
            row["tube_kV"],anode_angle=row["anode_angle_deg"],window_mat=row["tube_window_material"],
            window_thickness=row["tube_window_thickness_mm"],filter_mat=row["tube_filter_material"],filter_thickness=row["tube_filter_thickness_mm"],
            source_to_sample=row["tube_focal_to_sample_mm"])
        if not transmitted > PHOTONS_THREADSHOLD:
            continue
        density = get_density(element_concentrations)
        cos_in = surface_cosine(row["tube_azimuth_deg"], row["tube_elevation_deg"])
        cos_out = surface_cosine(row["detector_azimuth_deg"], row["detector_elevation_deg"])
        bulk = calculate_bulk_thickness_mm(
            element_concentrations, density, tube_energies, tube_flux, cos_in, cos_out
        )
        if bulk is None:
            # no line is excitable by the *filtered* spectrum -> no usable bulk thickness
            skipped_no_thickness += 1
            continue
        new_row = row.to_dict()
        new_row["base_setup_id"] = index
        new_row["sample_radius"] = radius
        new_row["beam_radius"]=beam_radius
        new_row["sample_composition"] = json.dumps(element_concentrations)
        new_row["sample_density_g_cm3"] = float(density)
        new_row["sample_thickness_mm"] = bulk["thickness_mm"]
        new_row["thickness_limiting_element"] = bulk["element"]
        new_row["thickness_limiting_line_keV"] = bulk["line_kev"]
        new_row["thickness_limiting_excitation_keV"] = bulk["excitation_kev"]
        new_row["simulation_id"]=simulation_id
        new_row["shard"]=simulation_id // shard_size
        new_row["row"]=simulation_id % shard_size 
        simulation_rows.append(new_row)
        simulation_id+=1
        print("Simulation done",simulation_id)
    if not simulation_rows:
        raise RuntimeError("No configurations passed the checks; no CSV was written.")
    simulation_parameters = pd.DataFrame(simulation_rows)
    simulation_parameters.to_csv(FILE_PATH, index=False)
    print(f"Saved {len(simulation_parameters):,} simulations to {FILE_PATH}")
    print(f"Skipped (no excitable line in filtered spectrum): {skipped_no_thickness:,}")
    print("Thickness mm  min/median/max: "
          f"{simulation_parameters['sample_thickness_mm'].min():.3f} / "
          f"{simulation_parameters['sample_thickness_mm'].median():.3f} / "
          f"{simulation_parameters['sample_thickness_mm'].max():.3f}")
    print(f"Shards: {simulation_parameters['shard'].nunique():,}")

if __name__ == "__main__":
    main()