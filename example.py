"""Build a brass XRF geometry using the feature variants in the reference example.

python full_xrf_example.py
python full_xrf_example.py --visualize
python full_xrf_example.py --run --photons 150000000 --threads 15

Requires roboaixrf and its configured Geant4/SpekPy environment.
"""

import argparse

from roboaixrf import (
    Collimator,
    Composition,
    Detector,
    Filter,
    Geometry,
    Housing,
    Internal_mask,
    Material,
    Placement,
    RoboAiXrfSimulation,
    Sample,
    TubePlacement,
    TubeWindow,
    XRayTube,
    XRFConfigure,
)


TUBE_CURRENT_MA = 1.0


def build_geometry():
    world = XRFConfigure(
        world_material=Material.geant4("G4_AIR"),
        world_size_x_mm=400.0,
        world_size_y_mm=400.0,
        world_size_z_mm=400.0,
    )

    # Mass fractions sum to one; density is an illustrative material input.
    brass = Material.custom_mat(
        material_name="ExampleBrass",
        density_g_cm3=8.5,
        compositions=[
            Composition(element="Cu", mass_fraction=0.70),
            Composition(element="Zn", mass_fraction=0.29),
            Composition(element="Sn", mass_fraction=0.01),
        ],
    )
    sample = Sample(
        name="sample",
        geometry=Geometry.rectangular(
            width_mm=15.0,
            height_mm=15.0,
            thickness_mm=1.0,
        ),
        material=brass,
    )
    world.add(sample)

    tube = XRayTube.create(
        name="xrftube",
        current_ma=TUBE_CURRENT_MA,
        voltage_kv=50.0,
        anode_angle_deg=15.0,
        anode_symbol="W",
        focal_spot_diameter_mm=0.05,
        tube_collimator_radius_mm=0.25,
        tube_window_to_virtual_collimator_distance_mm=100.0,
        tube_placement=TubePlacement(
            focal_spot_to_sample_distance_mm=150.0,
            tube_window_to_sample_distance_mm=140.0,
            elevation_deg=90.0,
            azimuth_deg=90.0,
        ),
    )
    tube.set_window(
        TubeWindow(
            name="tube_window",
            material=Material.geant4("G4_Be"),
            thickness_mm=0.01,
        )
    )

    # These represent separate layers, so no layer is filtered twice.
    tube.add_filter_spekpy({"element": "Al", "thickness_mm": 0.25})
    tube.add_filter_geant4(
        Filter(
            name="tube_Cu_filter",
            geometry=Geometry.circular(radius_mm=5.0, thickness_mm=0.025),
            material=Material.geant4("G4_Cu"),
            placement=Placement.in_front_of_tube_window(distance_mm=5.0),
        )
    )
    tube.add_filter_geant4(
        Filter(
            name="tube_Al_filter",
            geometry=Geometry.rectangular(
                width_mm=10.0,
                height_mm=10.0,
                thickness_mm=0.10,
            ),
            material=Material.geant4("G4_Al"),
            placement=Placement.in_front_of_tube_window(distance_mm=8.0),
        )
    )
    world.add(tube)

    detector = Detector(
        name="detector",
        geometry=Geometry.circular(radius_mm=4.0, thickness_mm=1.0),
        material=Material.geant4("G4_Si"),
        placement=Placement.face_sample(
            distance_mm=30.0,
            elevation_deg=90.0,
            azimuth_deg=45.0,
        ),
    )
    detector.add_housing(
        Housing.create(
            name="detector_housing",
            geometry=Geometry.detector_housing_circular_aperture(
                aperture_radius_mm=4.5,
                detector_clearance_mm=2.0,
                housing_wall_thickness_mm=1.0,
                cavity_wall_thickness_mm=0.5,
            ),
            housing_material=Material.geant4("G4_Al"),
            cavity_material=Material.geant4("G4_W"),
            inner_cavity_medium_material=Material.geant4("G4_Galactic"),
            window_material=Material.geant4("G4_Be"),
            window_thickness_mm=0.01,
        )
    )

    # Each mask sits within the clearance in front of the active detector.
    for element, thickness_mm, distance_mm in (
        ("Ti", 0.025, 0.15),
        ("Al", 0.075, 0.40),
        ("W", 0.10, 0.70),
    ):
        detector.add_internal_mask(
            Internal_mask(
                name=f"detector_{element}_mask",
                geometry=Geometry.circular_aperture(
                    aperture_radius_mm=3.1,
                    outer_radius_mm=4.0,
                    length_mm=thickness_mm,
                ),
                material=Material.geant4(f"G4_{element}"),
                placement=Placement.in_front_detector(distance_mm=distance_mm),
            )
        )

    # External components are spaced beyond the housing front.
    detector.add_filter(
        Filter(
            name="detector_Al_filter",
            geometry=Geometry.circular(radius_mm=5.0, thickness_mm=0.025),
            material=Material.geant4("G4_Al"),
            placement=Placement.in_front_detector(distance_mm=6.0),
        )
    )
    detector.add_collimator(
        collimator=Collimator(
            name="detector_circular_collimator",
            geometry=Geometry.circular_aperture(
                aperture_radius_mm=3.0,
                outer_radius_mm=5.0,
                length_mm=1.0,
            ),
            material=Material.geant4("G4_W"),
            placement=Placement.in_front_detector(distance_mm=8.0),
        )
    )
    detector.add_collimator(
        collimator=Collimator(
            name="detector_rectangular_collimator",
            geometry=Geometry.rectangular_aperture(
                aperture_width_mm=5.0,
                aperture_height_mm=5.0,
                outer_width_mm=10.0,
                outer_height_mm=10.0,
                length_mm=0.75,
            ),
            material=Material.custom_mat(
                material_name="ExampleCuW",
                density_g_cm3=1.0 / (0.50 / 8.96 + 0.50 / 19.30),
                compositions=[
                    Composition(element="Cu", mass_fraction=0.50),
                    Composition(element="W", mass_fraction=0.50),
                ],
            ),
            placement=Placement.in_front_detector(distance_mm=11.0),
        )
    )
    world.add(detector)
    return world


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Value must be at least 1.")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visualize", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--photons", type=positive_int, default=1_000_000)
    parser.add_argument("--threads", type=positive_int, default=1)
    parser.add_argument("--output", default="./runs/brass_xrf_example")
    args = parser.parse_args()

    simulation = RoboAiXrfSimulation(
        config=build_geometry(),
        config_path=args.output,
    )
    simulation.compile()

    if args.visualize:
        simulation.show_vis(beam_on=100, number_of_thread=1)

    if args.run:
        simulation.run(
            beam_on=args.photons,
            number_of_thread=args.threads,
            print_display=min(100_000, args.photons),
        )
        simulation.detector_noise(
            current=TUBE_CURRENT_MA,
            live_time=30,
            fwhm=140,
            fwhm_energy_kev=5.9,
            pile_up_window_us=0.1,
            detector_gain_kev=0.025,
            detector_zero_offset=0,
        )


if __name__ == "__main__":
    main()

