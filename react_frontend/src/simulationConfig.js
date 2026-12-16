
// Validate dimensions and other positive values
function positive(value, label) {
    if (!Number.isFinite(value) || value <= 0) {
        throw new Error(`${label} must be greater than zero`);
    }

    return value;
}


// Standard Geant4 material
function geant4(name) {
    if (
        typeof name !== 'string' ||
        !name.startsWith('G4_') ||
        name.length <= 3
    ) {
        throw new Error(`Invalid Geant4 material: ${name}`);
    }

    return {
        material_type: 'geant4',
        material_name: name
    };
}


// Sample material, including custom mixtures
function sampleMaterial(m) {
    if (m.g) {
        return geant4(m.g);
    }

    const compositions = Object.entries(m.comp).map(
        ([element, mass_fraction]) => {

            if (mass_fraction > 1) {
                throw new Error(`Invalid mass fraction for ${element}`);
            }

            return {
                element,
                mass_fraction: positive(mass_fraction, element)
            };
        }
    );

    const total = compositions.reduce(
        (sum, item) => sum + item.mass_fraction,
        0
    );

    if (Math.abs(total - 1) > 1e-6) {
        throw new Error('Mass fractions must sum to 1');
    }

    return {
        material_type: 'custom',
        material_name: m.n,
        density_g_cm3: positive(m.rho, 'Material density'),
        compositions
    };
}


// Circular or rectangular solid geometry
function solid(shape, thickness, radius, width, height, label) {

    if (shape === 'circ') {
        return {
            shape: 'Circular',
            thickness_mm: positive(thickness, `${label} thickness`),
            radius_mm: positive(radius, `${label} radius`)
        };
    }

    if (shape === 'rect') {
        return {
            shape: 'Rectangular',
            thickness_mm: positive(thickness, `${label} thickness`),
            width_mm: positive(width, `${label} width`),
            height_mm: positive(height, `${label} height`)
        };
    }

    throw new Error(`Unknown ${label} shape: ${shape}`);
}


// Placement facing the sample
function faceSample(c) {

    if (
        !Number.isFinite(c.elev) ||
        c.elev < 0 ||
        c.elev > 180 ||
        !Number.isFinite(c.az)
    ) {
        throw new Error('Invalid placement angles');
    }

    return {
        position: {
            reference: 'sample',
            distance_mm: positive(c.dist, 'Sample distance'),
            elevation_deg: c.elev,
            azimuth_deg: c.az
        },

        orientation: {
            mode: 'face_sample'
        }
    };
}


// Placement relative to a detector or tube window
function inherited(reference, distance) {
    return {
        position: {
            reference,
            distance_mm: positive(
                distance,
                `${reference} component distance`
            )
        },

        orientation: {
            mode: 'inherient'
        }
    };
}


// Collimator or internal mask geometry
function aperture(row, label) {

    const length_mm = positive(row.th, `${label} length`);

    if (row.shape === 'circ') {

        const aperture_radius_mm = positive(
            row.a,
            `${label} aperture radius`
        );

        const outer_radius_mm = positive(
            row.outerR,
            `${label} outer radius`
        );

        if (outer_radius_mm <= aperture_radius_mm) {
            throw new Error(
                `${label}: outer radius must exceed aperture radius`
            );
        }

        return {
            shape: 'Circular aperture',
            aperture_shape: 'Circular',
            aperture_radius_mm,
            outer_radius_mm,
            length_mm
        };
    }

    if (row.shape === 'rect') {

        const aperture_width_mm = positive(
            row.aw, `${label} aperture width`
        );

        const aperture_height_mm = positive(
            row.ah, `${label} aperture height`
        );

        const outer_width_mm = positive(
            row.ow, `${label} outer width`
        );

        const outer_height_mm = positive(
            row.oh, `${label} outer height`
        );

        if (
            outer_width_mm <= aperture_width_mm ||
            outer_height_mm <= aperture_height_mm
        ) {
            throw new Error(
                `${label}: outer dimensions must exceed aperture dimensions`
            );
        }

        return {
            shape: 'Rectangular aperture',
            aperture_shape: 'Rectangular',
            aperture_width_mm,
            aperture_height_mm,
            outer_width_mm,
            outer_height_mm,
            length_mm
        };
    }

    throw new Error(`Unknown ${label} shape`);
}


// Main configuration converter
export function buildSimulationConfig(c, spekpyFilter) {

    const { s, t, d, p, mat } = c;


    // Spectrum source validation
    if (t.src !== 'spekpy') {
        throw new Error(
            'Source spectrum upload is not connected to the backend yet'
        );
    }

    if (t.filter !== 'none' && !spekpyFilter) {
        throw new Error('Unknown SpekPy filter');
    }

    if (!['reflection', 'transmission'].includes(t.type)) {
        throw new Error('Unsupported tube type');
    }

    const target_thickness_um =
        t.type === 'transmission'
            ? positive(t.targetThickness, 'Transmission target thickness')
            : 0;


    // Separate detector components
    const detector_filters = [];
    const internal_masks = [];
    const detector_collimators = [];

    for (const [i, row] of d.parts.entries()) {

        const label = `Detector component ${i + 1}`;

        if (!['filt', 'mask', 'coll'].includes(row.kind)) {
            throw new Error(`${label}: unknown type`);
        }

        if (row.kind === 'mask' && !d.housing) {
            throw new Error(`${label}: masks require housing`);
        }

        const part = {
            name: `detector_${row.kind}_${i + 1}`,

            material: geant4(row.m),

            geometry: row.kind === 'filt'
                ? solid(
                    row.shape,
                    row.th,
                    row.a,
                    row.w,
                    row.h,
                    label
                )
                : aperture(row, label),

            placement: inherited('detector', row.dist)
        };

        if (row.kind === 'filt') {
            detector_filters.push(part);
        }

        if (row.kind === 'mask') {
            internal_masks.push(part);
        }

        if (row.kind === 'coll') {
            detector_collimators.push(part);
        }
    }


    return {

        // WORLD
        world: {
            world_material: geant4(s.env),

            world_size_x_mm: positive(s.wx, 'World X'),
            world_size_y_mm: positive(s.wy, 'World Y'),
            world_size_z_mm: positive(s.wz, 'World Z')
        },


        // SAMPLE
        sample: {
            name: s.name,

            material: sampleMaterial(mat),

            geometry: solid(
                s.shape,
                s.t,
                s.r,
                s.w,
                s.h,
                'Sample'
            )
        },


        // X-RAY TUBE
        xray_tube: {
            name: t.name,

            is_spekpy_tube: true,
            spectrum_file_path: null,

            current_ma: positive(t.ma, 'Tube current'),
            voltage_kv: positive(t.kv, 'Tube voltage'),

            anode_symbol: t.anode,

            anode_angle_deg: positive(
                t.angle, 'Anode angle'
            ),

            tube_type: t.type,
            target_thickness_um,

            focal_spot_diameter_mm: positive(
                t.spot, 'Focal spot diameter'
            ),

            tube_collimator_radius_mm: positive(
                t.collR, 'Virtual collimator radius'
            ),

            tube_window_to_virtual_collimator_distance_mm: positive(
                t.coll, 'Window to collimator distance'
            ),

            tube_window_to_sample_distance_mm: positive(
                t.win, 'Window to sample distance'
            ),

            placement: faceSample(t),


            // Tube window
            tube_window: {
                name: 'tube_window',

                material: geant4('G4_Be'),

                thickness_mm: positive(
                    t.be, 'Tube window thickness'
                ) / 1000
            },


            // SpekPy filters
            tube_filter_spekpy: spekpyFilter
                ? [{
                    element: spekpyFilter.m,

                    thickness_mm: positive(
                        spekpyFilter.t,
                        'SpekPy filter thickness'
                    )
                }]
                : [],


            // Physical Geant4 filters
            tube_filters_geant4: t.g4f.map((row, i) => ({

                name: `tube_filter_${i + 1}`,

                material: geant4(row.m),

                geometry: solid(
                    row.shape,
                    row.th,
                    row.r,
                    row.w,
                    row.h,
                    `Tube filter ${i + 1}`
                ),

                placement: inherited(
                    'tube_window',
                    row.dist
                )
            }))
        },


        // DETECTOR
        detector: {
            name: d.name,

            material: geant4(d.mat),

            geometry: solid(
                d.shape,
                d.t,
                d.r,
                d.w,
                d.h,
                'Detector'
            ),

            placement: faceSample(d),

            detector_filters,
            internal_masks,
            detector_collimators,


            // Detector housing
            housing: d.housing ? {

                name: 'detector_housing',

                geometry: {
                    shape: 'Detector housing',

                    aperture_shape: 'Circular',

                    aperture_radius_mm: positive(
                        d.ap, 'Housing aperture radius'
                    ),

                    detector_clearance_mm: positive(
                        d.clr, 'Detector clearance'
                    ),

                    housing_wall_thickness_mm: positive(
                        d.wall, 'Housing wall thickness'
                    ),

                    cavity_wall_thickness_mm: positive(
                        d.cav, 'Cavity wall thickness'
                    )
                },

                housing_material: geant4(d.hmat),

                cavity_wall_material: geant4(d.cmat),

                inner_cavity_medium_material: geant4(d.inner),

                window_material: geant4(d.wmat),

                window_thickness_mm: positive(
                    d.wt, 'Detector window thickness'
                ) / 1000

            } : null
        },


        // PHYSICS
        physics: {

            interaction_bias_use: p.bias,

            secondary_splitting_use: p.split,

            flu_use: p.fluo,

            auger_use: p.auger,

            pixe_use: p.pixe,

            ignore_cut_use: p.ign,

            flu_dataset_name: p.ds,

            maximum_energy: p.emax,

            phot_factor: p.fpe,

            compt_factor: p.fco,

            rayl_factor: p.fra,

            electron_cut: p.ce,

            gamma_cut: p.cg,

            positron_cut: p.cp,

            proton_cut: p.cpr
        }
    };
}
