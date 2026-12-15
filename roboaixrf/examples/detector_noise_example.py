import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from roboaixrf.detector_noise.pipeline import apply_detectornoise
from roboaixrf.detector_noise.xray_tube import get_flu


def main(root_path: Path, beam_on: int) -> None:
    if not root_path.is_file():
        raise FileNotFoundError(f"ROOT file not found: {root_path}")

    if beam_on < 2:
        raise ValueError("beam_on must be at least 2.")

    # Calculate beam area in cm²
    d1 = 130 - 30
    d2 = 30

    radius_cm = (0.15 * (d1 + d2) / d2) / 10
    area_cm2 = np.pi * radius_cm**2

    # Generate X-ray tube spectrum
    _, _, total_fluence = get_flu(
        voltage=50,
        anode_degree=15,
        anode_target_material="W",
        mas=0.5,
        filters=[{"element": "Al", "thickness_mm": 0.001}],
        source_to_tube_collimator_mm=1,
        tube_type="reflection",
        target_thickness_um=0,
    )

    total_photons = total_fluence * area_cm2

    print(f"Incident photons: {total_photons:,.0f}")

    # Apply detector response
    (
        noisy_counts,
        energy_kev,
        expected_counts,
        _channel_yield,
        channel_se,
        *_,
    ) = apply_detectornoise(
        root_path=str(root_path),
        beam_on=beam_on,
        number_of_photon=total_photons,
        fwhm=140,
        fwhm_energy=5.9,
        live_time=30,
        pile_up_window=0.1,
        detector_zero_offset=0,
        detector_gain=0.025,
    )

    scaled_se = channel_se * total_photons

    # Plot spectra
    fig, ax = plt.subplots(1, 2, figsize=(14, 6))

    ax[0].step(
        energy_kev,
        noisy_counts,
        where="mid",
        label="Noisy spectrum",
    )

    ax[0].set_title("Simulated detector response")
    ax[0].set_xlabel("Energy (keV)")
    ax[0].set_ylabel("Counts")
    ax[0].legend()

    ax[1].step(
        energy_kev,
        expected_counts,
        where="mid",
        label="Expected counts",
    )

    ax[1].fill_between(
        energy_kev,
        np.maximum(expected_counts - scaled_se, 0),
        expected_counts + scaled_se,
        step="mid",
        alpha=0.3,
        label="±1 Monte Carlo standard error",
    )

    ax[1].set_title("Expected spectrum with uncertainty")
    ax[1].set_xlabel("Energy (keV)")
    ax[1].set_ylabel("Counts")
    ax[1].legend()

    fig.tight_layout()
    plt.show()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RoboAI XRF detector noise example")

    parser.add_argument(
        "root_path",
        type=Path,
        help="Path to the Geant4 ROOT file",
    )

    parser.add_argument(
        "--beam-on",
        type=int,
        required=True,
        help="Number of simulated primary photons",
    )

    args = parser.parse_args()

    main(args.root_path, args.beam_on)
