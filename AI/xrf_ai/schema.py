"""Explicit input allowlist: sample labels and campaign bookkeeping never enter it."""
import hashlib
import json

import numpy as np

ELEMENTS = tuple("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U".split())

NUMERIC_FIELDS = (
    'tube_kV', 'anode_angle_deg', 'focal_spot_diameter_mm',
    'tube_focal_to_sample_mm', 'tube_to_collimator_mm',
    'tube_window_thickness_mm', 'collimator_radius_mm',
    'tube_filter_thickness_mm', 'tube_azimuth_deg', 'tube_elevation_deg',
    'detector_radius_mm', 'detector_thickness_mm', 'detector_to_sample_mm',
    'detector_azimuth_deg', 'detector_elevation_deg',
    'detector_window_thickness_mm', 'housing_aperture_radius_mm',
    'current_ma', 'live_time_s', 'fwhm_ev', 'fwhm_reference_energy_kev',
    'pileup_window_us', 'gain_kev_per_channel', 'zero_offset_kev',
)
CATEGORICAL_FIELDS = (
    'tube_window_material', 'tube_filter_material', 'detector_window_material',
    'housing_wall_material', 'cavity_wall_material', 'anode_material',
    'detector_material',
)
KINDS = ('clean_yield', 'simulated_counts', 'measured_counts', 'demo_counts')
SPLITS = ('train', 'validation', 'calibration', 'test')


def composition(value):
    """Merge Geant4 elemental aliases and reject unsupported or invalid labels."""
    while isinstance(value, (str, bytes)):
        value = json.loads(value)
    if not isinstance(value, dict) or not value:
        raise ValueError('Composition must be a nonempty element-to-mass-fraction mapping')
    result = {}
    for key, fraction in value.items():
        symbol = str(key).removeprefix('G4_')
        if symbol not in ELEMENTS:
            raise ValueError(f'Unsupported element label: {key}')
        fraction = float(fraction)
        if not np.isfinite(fraction) or fraction < 0:
            raise ValueError('Mass fractions must be finite and nonnegative')
        result[symbol] = result.get(symbol, 0.0) + fraction
    total = sum(result.values())
    if not np.isclose(total, 1.0, rtol=0, atol=1e-4):
        raise ValueError(f'Mass fractions must sum to one, got {total}')
    return {k: v / total for k, v in sorted(result.items()) if v > 0}


def composition_key(value):
    normalized = {k: round(v, 12) for k, v in composition(value).items()}
    return hashlib.sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()


def input_metadata(values):
    """Return only independently available instrument settings, with missing indicators."""
    numbers = []
    for field in NUMERIC_FIELDS:
        value = values.get(field)
        number = np.nan if value is None or value == '' else float(value)
        if np.isinf(number):
            raise ValueError(f'Infinite metadata value: {field}')
        numbers.append(number)
    categories = [str(values.get(k, '') or '').removeprefix('G4_')
                  for k in CATEGORICAL_FIELDS]
    return np.asarray(numbers, dtype=np.float32), categories


def grouped_splits(keys, seed=42):
    """Freeze composition groups before augmentation; reserve four disjoint subsets."""
    groups = sorted(set(keys))
    if len(groups) < 8:
        raise ValueError('At least eight distinct composition groups are needed for four splits')
    rng = np.random.default_rng(seed)
    rng.shuffle(groups)
    held_out = max(1, int(round(len(groups) * 0.1)))
    mapping = {}
    for i, key in enumerate(groups):
        mapping[key] = ('test' if i < held_out else
                        'calibration' if i < 2 * held_out else
                        'validation' if i < 3 * held_out else 'train')
    return np.asarray([mapping[k] for k in keys])

