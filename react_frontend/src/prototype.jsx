import React, { useEffect, useRef, useState } from 'react';
import FullscreenPanel from './FullscreenPanel.jsx';
import { duration, noiseRequest, spectrumCsv } from './results.js';
import {
    refreshQuota, simulationInactive, useCompletedSimulations, useDetectorNoise, useSpectra
} from './useResults.js';
import { buildSimulationConfig } from './simulationConfig.js';
import { createRoot } from 'react-dom/client';
import { flushSync } from 'react-dom';
import Geometry3D from './Geometry3D.jsx';
import {
    initializeSession,
    runSimulation,
    getCurrentSimulation,
    stopSimulation,
    watchJob
} from './backendApi.js';
import { clamp, separation } from './geometryMath.js';

// Shared helpers for the parameter editor and simulation views.
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
}[c]));
const clone = o => JSON.parse(JSON.stringify(o));
const rad = a => a * Math.PI / 180;
const pad = n => String(n).padStart(2, '0');
/* Elements: K/L absorption edges (keV), fluorescence yield, lines [name, keV, relative intensity] */
const EL = {
    Al: [1.56, .04, [['Kα', 1.487, 1]]],
    Si: [1.839, .05, [['Kα', 1.740, 1]]],
    Ca: [4.038, .16, [['Kα', 3.692, 1], ['Kβ', 4.013, .13]]],
    Ti: [4.966, .22, [['Kα', 4.511, 1], ['Kβ', 4.932, .13]]],
    Cr: [5.989, .29, [['Kα', 5.415, 1], ['Kβ', 5.947, .13]]],
    Mn: [6.539, .31, [['Kα', 5.899, 1], ['Kβ', 6.490, .13]]],
    Fe: [7.112, .35, [['Kα', 6.404, 1], ['Kβ', 7.058, .13]]],
    Co: [7.709, .38, [['Kα', 6.930, 1], ['Kβ', 7.649, .13]]],
    Ni: [8.333, .41, [['Kα', 7.478, 1], ['Kβ', 8.265, .135]]],
    Cu: [8.979, .44, [['Kα', 8.048, 1], ['Kβ', 8.905, .135]]],
    Zn: [9.659, .47, [['Kα', 8.639, 1], ['Kβ', 9.572, .135]]],
    Zr: [17.998, .72, [['Kα', 15.775, 1], ['Kβ', 17.668, .16]]],
    Mo: [20.0, .76, [['Kα', 17.479, 1], ['Kβ', 19.608, .16]]],
    Ag: [25.514, .83, [['Kα', 22.163, 1], ['Kβ', 24.942, .17]]],
    Sn: [29.2, .86, [['Kα', 25.271, 1], ['Kβ', 28.486, .17]]],
    W: [10.207, .26, [['Lα', 8.398, 1], ['Lβ', 9.672, .6], ['Lγ', 11.286, .1]]],
    Au: [11.919, .32, [['Lα', 9.713, 1], ['Lβ', 11.443, .6]]],
    Pb: [13.035, .36, [['Lα', 10.551, 1], ['Lβ', 12.614, .6]]]
};
const ANODE = {
    W: { edge: 10.207, lines: [['W Lα', 8.398, 1], ['W Lβ', 9.672, .6], ['W Lγ', 11.286, .1]] },
    Rh: { edge: 23.22, lines: [['Rh Kα', 20.216, 1], ['Rh Kβ', 22.724, .17]] },
    Mo: { edge: 20.0, lines: [['Mo Kα', 17.479, 1], ['Mo Kβ', 19.608, .16]] },
    Ag: { edge: 25.514, lines: [['Ag Kα', 22.163, 1], ['Ag Kβ', 24.942, .17]] },
    Cu: { edge: 8.979, lines: [['Cu Kα', 8.048, 1], ['Cu Kβ', 8.905, .14]] }
};
/* Linear attenuation coefficients (1/mm), power-law approximation, illustration only */
const MU = {
    Al: E => 7.07 * (10 / E) ** 3,
    Cu: E => (E > 8.98 ? 192.6 : 25.7) * (10 / E) ** 3,
    Be: E => 30.9 * (2 / E) ** 3,
    Si: E => 7.9 * (10 / E) ** 3,
    Ge: E => (E > 11.1 ? 21.3 : 3) * (20 / E) ** 3,
    CdTe: E => (E > 26.7 ? 17.5 : 2.9) * (30 / E) ** 3,
    air: E => .063 * (2 / E) ** 3
};
const FILTERS = {
    none: null,
    'Al0.5': { m: 'Al', t: .5, n: 'Al 0.5 mm' },
    Al1: { m: 'Al', t: 1, n: 'Al 1 mm' },
    Al2: { m: 'Al', t: 2, n: 'Al 2 mm' },
    'Cu0.1': { m: 'Cu', t: .1, n: 'Cu 0.1 mm' }
};
const PRESETS = {
    '1e4': { n: 'Quick preview', ev: 1e4, min: 1 },
    '1e5': { n: 'Standard', ev: 1e5, min: 6 },
    '1e6': { n: 'High precision', ev: 1e6, min: 50 }
};
const evTxt = ev => (ev >= 1e6 ? ev / 1e6 + 'M' : ev / 1e3 + 'k') + ' events';
const PM = {
    Fe: {
        s: 'Fe',
        n: 'Iron',
        g: 'G4_Fe',
        rho: 7.874,
        comp: { Fe: 1 }
    },
    Cu: {
        s: 'Cu',
        n: 'Copper',
        g: 'G4_Cu',
        rho: 8.96,
        comp: { Cu: 1 }
    },
    Al: {
        s: 'Al',
        n: 'Aluminum',
        g: 'G4_Al',
        rho: 2.699,
        comp: { Al: 1 }
    },
    Ti: {
        s: 'Ti',
        n: 'Titanium',
        g: 'G4_Ti',
        rho: 4.54,
        comp: { Ti: 1 }
    },
    Ni: {
        s: 'Ni',
        n: 'Nickel',
        g: 'G4_Ni',
        rho: 8.902,
        comp: { Ni: 1 }
    },
    Zn: {
        s: 'Zn',
        n: 'Zinc',
        g: 'G4_Zn',
        rho: 7.133,
        comp: { Zn: 1 }
    },
    Ag: {
        s: 'Ag',
        n: 'Silver',
        g: 'G4_Ag',
        rho: 10.5,
        comp: { Ag: 1 }
    },
    Au: {
        s: 'Au',
        n: 'Gold',
        g: 'G4_Au',
        rho: 19.32,
        comp: { Au: 1 }
    },
    Pb: {
        s: 'Pb',
        n: 'Lead',
        g: 'G4_Pb',
        rho: 11.35,
        comp: { Pb: 1 }
    },
    SS304: {
        s: '304',
        n: 'Stainless steel 304',
        rho: 8,
        comp: {
            Fe: .7,
            Cr: .19,
            Ni: .09,
            Mn: .02
        }
    },
    Brass: {
        s: 'CuZn',
        n: 'Brass',
        rho: 8.5,
        comp: { Cu: .65, Zn: .35 }
    },
    CuW: {
        s: 'CuW',
        n: 'Copper-tungsten',
        rho: 9,
        comp: { Cu: .5, W: .5 }
    }
};
// Geant4 identifiers are stored separately from their user-facing labels.
// This catalog covers elemental materials and common compounds; the backend
// remains responsible for validating the complete installed material database.
const MATERIAL_FIELDS = new Set(['s.g4', 's.env', 'd.mat', 'd.hmat', 'd.cmat', 'd.inner', 'd.wmat']);
const MATERIAL_LISTS = new Set(['t.g4f', 'd.parts']);
const ELEMENT_SYMBOLS = 'H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf'.split(' ');
const MATERIAL_ALIASES = new Map();
const materialKey = v => String(v ?? '').trim().toLowerCase().replace(/^g4_/, '').replace(/[ _-]+/g, '');

function addMaterial(id, ...names) {
    for (const name of [id, ...names]) MATERIAL_ALIASES.set(materialKey(name), id)
}
for (const symbol of ELEMENT_SYMBOLS) addMaterial('G4_' + symbol, symbol);
for (const m of Object.values(PM)) if (m.g) addMaterial(m.g, m.n, m.s);
for (const [id, ...names] of [
    ['G4_Galactic', 'Vacuum', 'Galactic'],
    ['G4_AIR', 'Air'],
    ['G4_WATER', 'Water', 'H2O'],
    ['G4_CADMIUM_TELLURIDE', 'CdTe', 'Cadmium telluride'],
    ['G4_SILICON_DIOXIDE', 'SiO2', 'Silicon dioxide'],
    ['G4_ALUMINUM_OXIDE', 'Al2O3', 'Aluminum oxide', 'Aluminium oxide'],
    ['G4_BERYLLIUM_OXIDE', 'BeO', 'Beryllium oxide'],
    ['G4_CARBON_DIOXIDE', 'CO2', 'Carbon dioxide'],
    ['G4_KAPTON', 'Kapton'],
    ['G4_POLYETHYLENE', 'Polyethylene'],
    ['G4_PLEXIGLASS', 'Plexiglass', 'PMMA'],
    ['G4_TEFLON', 'Teflon', 'PTFE'],
    ['G4_STAINLESS-STEEL', 'Stainless steel'],
    ['G4_Al', 'Aluminium'],
    ['G4_Si', 'Silicon'],
    ['G4_Ge', 'Germanium'],
    ['G4_Be', 'Beryllium'],
    ['G4_W', 'Tungsten'],
    ['G4_He', 'Helium'],
    ['G4_C', 'Carbon'],
    ['G4_H', 'Hydrogen'],
    ['G4_O', 'Oxygen'],
    ['G4_N', 'Nitrogen']
]) addMaterial(id, ...names);

function materialId(value) {
    const raw = String(value ?? '').trim();
    return MATERIAL_ALIASES.get(materialKey(raw)) ?? raw;
}

function materialLabel(value) {
    return String(value ?? '').replace(/^G4_/i, '');
}

function materialRows(rows) {
    return rows.map(row => ({ ...row, m: materialId(row.m) }));
}

function normalizeMaterialState(config) {
    for (const field of MATERIAL_FIELDS) {
        const [g, k] = field.split('.');
        if (typeof config[g]?.[k] === 'string') config[g][k] = materialId(config[g][k]);
    }
    for (const field of MATERIAL_LISTS) {
        const [g, k] = field.split('.');
        if (Array.isArray(config[g]?.[k])) config[g][k] = materialRows(config[g][k]);
    }
    return config;
}
const materialSuggestions = [...new Set(MATERIAL_ALIASES.values())].map(materialLabel);

function MaterialSuggestions() {
    return <datalist id="g4-material-options">
        {materialSuggestions.map(m => <option key={m} value={m} />)}
    </datalist>
}

const N_AN = {
    W: 'tungsten',
    Rh: 'rhodium',
    Mo: 'molybdenum',
    Ag: 'silver',
    Cu: 'copper'
}, N_DET = { G4_Si: 'Si', G4_CADMIUM_TELLURIDE: 'CdTe', G4_Ge: 'Ge' }, N_ENV = { G4_Galactic: 'vacuum', G4_AIR: 'air', G4_He: 'helium' };
const DEF = {
    s: {
        mat: 'Fe',
        shape: 'rect',
        w: 10,
        h: 10,
        r: 5,
        t: .1,
        env: 'G4_Galactic',
        name: 'sample',
        g4: '',
        wx: 300,
        wy: 300,
        wz: 300
    },
    t: {
        src: 'spekpy',
        file: '',
        kv: 50,
        ma: 1,
        anode: 'W',
        filter: 'Al0.5',
        dist: 140,
        az: 90,
        angle: 15,
        type: 'reflection',
        spot: .05,
        be: 1,
        win: 130,
        elev: 90,
        coll: 100,
        collR: .15,
        name: 'xrftube',
        g4f: []
    },
    d: {
        mat: 'G4_Si',
        r: 4,
        t: 1,
        dist: 17,
        az: 50,
        housing: true,
        name: 'detector',
        shape: 'circ',
        elev: 90,
        ap: 5,
        clr: 2,
        wall: 1,
        cav: 1,
        hmat: 'G4_Al',
        cmat: 'G4_W',
        inner: 'G4_Galactic',
        wmat: 'G4_Be',
        wt: 10,
        parts: []
    },
    r: { name: 'fe_50kv_02', preset: '1e5', seed: 42 },
    p: {
        fluo: true,
        auger: true,
        pixe: false,
        bias: true,
        split: true,
        ign: true,
        ds: 'ANSTO',
        emax: 1000,
        fpe: 10,
        fco: 10,
        fra: 10,
        ce: .01,
        cg: .01,
        cp: .01,
        cpr: .01
    },
    x: {
        live: 30,
        fwhm: 140,
        ref: 5.9,
        pu: .1,
        gain: .025,
        zero: 0,
        fano: .115,
        pair: 3.6,
        ch: 2048,
        chunk: 3000000,
        buckets: 65
    }
};
const LISTDEF = {    
't.g4f': { m: 'G4_Al', th: .5 }, 'd.parts': {
        kind: 'coll',
        shape: 'circ',
        m: 'G4_W',
        a: 2,
        th: 1
    }
};
const LISTCOLS = {
    't.g4f': [['m', 'Material', 'text'], ['th', 'Thickness mm', 'num']],
    'd.parts': [
        ['kind', 'Type', 'sel', [['coll', 'Collimator'], ['mask', 'Mask'], ['filt', 'Filter']]],
        ['shape', 'Shape', 'sel', [['circ', 'Circle'], ['rect', 'Rectangle']]],
        ['m', 'Material', 'text'],
        ['a', 'Aperture / side mm', 'num'],
        ['th', 'Thickness mm', 'num']
    ]
};

const rect = () => S.s.shape === 'rect', hous = () => S.d.housing;
const STEPS = [
    {
        id: 'sample',
        n: 'Sample',
        lead: 'The sample to analyze: its material, size and thickness, and what it is measured in.',
        basic: [
            { t: 'x', k: 'mat' },
            {
                k: 's.shape',
                t: 'seg',
                l: 'Shape',
                opts: [['rect', 'Rectangle'], ['circ', 'Circle']],
                o: 'Shape'
            },
            {
                t: 'row',
                f: [
                    {
                        k: 's.w',
                        l: 'Width',
                        u: 'mm',
                        o: 'Width (mm)',
                        when: rect
                    },
                    {
                        k: 's.h',
                        l: 'Height',
                        u: 'mm',
                        o: 'Height (mm)',
                        when: rect
                    },
                    {
                        k: 's.r',
                        l: 'Radius',
                        u: 'mm',
                        o: 'Radius (mm)',
                        when: () => !rect()
                    },
                    {
                        k: 's.t',
                        l: 'Thickness',
                        u: 'mm',
                        h: 'Fluorescence only comes from the surface layer: for iron it saturates beyond about 0.05 mm, so a thicker sample is not brighter.',
                        o: 'Thickness (mm)'
                    }
                ]
            },
            {
                k: 's.env',
                t: 'seg',
                l: 'Atmosphere',
                opts: [['G4_Galactic', 'Vacuum'], ['G4_AIR', 'Air'], ['G4_He', 'Helium']],
                h: 'What fills the beam path. Air absorbs fluorescence below 4 keV (light elements such as Al and Si), so use vacuum or helium for light elements.',
                o: 'World material'
            }
        ],
        adv: [
            {
                k: 's.name',
                t: 'text',
                l: 'Sample name',
                o: 'Sample name'
            },
            {
                k: 's.g4',
                t: 'text',
                l: 'Geant4 material name',
                ph: 'e.g. SILICON_DIOXIDE',
                h: 'Overrides the material selected above; leave empty to use that selection.',
                o: 'Geant4 Material'
            },
            {
                t: 'row',
                f: [
                    {
                        k: 's.wx',
                        l: 'World X',
                        u: 'mm',
                        h: 'Size of the whole simulation world; it only needs to fit every part. The Setup checklist warns when it is too small.',
                        o: 'World X (mm)'
                    },
                    {
                        k: 's.wy',
                        l: 'World Y',
                        u: 'mm',
                        o: 'World Y (mm)'
                    },
                    {
                        k: 's.wz',
                        l: 'World Z',
                        u: 'mm',
                        o: 'World Z (mm)'
                    }
                ]
            }
        ]
    },
    {
        id: 'tube',
        n: 'X-ray tube',
        lead: 'The X-rays that hit the sample: how energetic, how intense, and which filter they pass through.',
        basic: [
            {
                k: 't.src',
                t: 'seg',
                l: 'Spectrum source',
                opts: [['spekpy', 'From parameters'], ['file', 'Upload file']],
                h: 'Usually “From parameters” (computed by SpekPy). Upload only when you have a vendor or measured tube spectrum.',
                o: 'Spectrum source'
            },
            {
                k: 't.file',
                t: 'file',
                l: 'Tube spectrum file',
                when: () => S.t.src === 'file',
                h: 'Two columns: energy (keV), intensity. The prototype does not parse the file; results are still illustrated from the parameters.'
            },
            {
                k: 't.kv',
                t: 'range',
                l: 'Voltage',
                u: 'kV',
                min: 10,
                max: 60,
                step: 1,
                h: 'Sets the maximum photon energy. To excite an element’s K lines the voltage must be above its K absorption edge; 2–5× the edge usually works best.',
                o: 'Voltage (kV)'
            },
            { t: 'd', k: 'exc' },
            {
                t: 'row',
                f: [
                    {
                        k: 't.ma',
                        l: 'Current',
                        u: 'mA',
                        step: .1,
                        h: 'Changes only the intensity (count rate), not the spectrum shape.',
                        o: 'Current (mA)'
                    },
                    {
                        k: 't.anode',
                        t: 'sel',
                        l: 'Anode',
                        opts: [
                            ['W', 'W · tungsten'],
                            ['Rh', 'Rh · rhodium'],
                            ['Mo', 'Mo · molybdenum'],
                            ['Ag', 'Ag · silver'],
                            ['Cu', 'Cu · copper']
                        ],
                        h: 'The anode’s own characteristic lines scatter off the sample into the detector, so the anode’s peaks also appear in the spectrum.',
                        o: 'Anode'
                    }
                ]
            },
            {
                k: 't.filter',
                t: 'seg',
                l: 'Tube filter',
                u: 'mm',
                opts: [['none', 'None'], ['Al0.5', 'Al 0.5'], ['Al1', 'Al 1'], ['Al2', 'Al 2'], ['Cu0.1', 'Cu 0.1']],
                h: 'Absorbs low-energy photons and lowers the background, at the cost of total intensity.',
                o: 'SpekPy filters'
            },
            {
                t: 'row',
                f: [
                    {
                        k: 't.dist',
                        l: 'Distance',
                        u: 'mm',
                        h: 'From the tube’s focal spot to the center of the sample. The tube moves as one unit: its window and virtual collimator (Advanced settings) move with it. You can also drag the tube in the top view.',
                        o: 'Focal spot → sample (mm)'
                    },
                    {
                        k: 't.az',
                        l: 'Azimuth',
                        u: '°',
                        min: -360,
                        h: 'Angle around the sample in the top view (you can also drag the tube there). Its difference from the detector azimuth sets the scattering angle, and so the position of the Compton peak.',
                        o: 'Azimuth (deg)'
                    }
                ]
            }
        ],
        adv: [
            {
                t: 'row',
                f: [
                    {
                        k: 't.angle',
                        l: 'Anode angle',
                        u: '°',
                        o: 'Anode angle (deg)'
                    },
                    {
                        k: 't.type',
                        t: 'sel',
                        l: 'Tube type',
                        opts: [['reflection', 'Reflection'], ['transmission', 'Transmission']],
                        o: 'Tube type'
                    },
                    {
                        k: 't.spot',
                        l: 'Focal spot dia.',
                        u: 'mm',
                        o: 'Focal spot diameter (mm)'
                    }
                ]
            },
            {
                t: 'row',
                f: [
                    {
                        k: 't.be',
                        l: 'Be window',
                        u: 'µm',
                        h: 'The original UI takes this in mm (0.001 mm = 1 µm).',
                        o: 'Window thickness (mm)'
                    },
                    {
                        k: 't.win',
                        l: 'Window → sample',
                        u: 'mm',
                        o: 'Window → sample (mm)'
                    },
                    {
                        k: 't.elev',
                        l: 'Elevation',
                        u: '°',
                        min: 0,
                        max: 180,
                        h: 'Preview convention: 90° is horizontal; confirm the backend convention.',
                        o: 'Elevation (deg)'
                    }
                ]
            },
            {
                t: 'row',
                f: [
                    {
                        k: 't.coll',
                        l: 'Window → virtual collimator',
                        u: 'mm',
                        h: 'The virtual collimator only limits beam divergence in the simulation; it is not a physical part.',
                        o: 'Window → virtual collimator (mm)'
                    },
                    {
                        k: 't.collR',
                        l: 'Virtual collimator radius',
                        u: 'mm',
                        o: 'Virtual collimator radius (mm)'
                    }
                ]
            },
            {
                k: 't.name',
                t: 'text',
                l: 'Tube name',
                o: 'Tube name'
            },
            {
                k: 't.g4f',
                t: 'list',
                l: 'Physical filters (Geant4)',
                addl: 'Add physical filter',
                empty: 'No physical filters.',
                h: 'Real metal plates at the tube window, transported by Geant4: more realistic but slower. “Tube filter” above only modifies the source spectrum.',
                o: 'Geant4 filters'
            }
        ]
    },
    {
        id: 'detector',
        n: 'Detector',
        lead: 'The detector that collects the fluorescence: its material, size and position.',
        basic: [
            {
                k: 'd.mat',
                t: 'seg',
                l: 'Detector material',
                opts: [['G4_Si', 'Silicon'], ['G4_CADMIUM_TELLURIDE', 'CdTe'], ['G4_Ge', 'Germanium']],
                h: 'Silicon suits about 1–25 keV. For the high-energy K lines of Ag, Sn and similar elements, CdTe is more efficient.',
                o: 'Detector material'
            },
            {
                t: 'row',
                f: [
                    {
                        k: 'd.r',
                        l: 'Active radius',
                        u: 'mm',
                        o: 'Radius (mm)'
                    },
                    {
                        k: 'd.t',
                        l: 'Thickness',
                        u: 'mm',
                        h: 'Thicker absorbs more high-energy photons: 1 mm of silicon absorbs about 60% at 20 keV.',
                        o: 'Thickness (mm)'
                    }
                ]
            },
            {
                t: 'row',
                f: [
                    {
                        k: 'd.dist',
                        l: 'Distance',
                        u: 'mm',
                        h: 'From the detector to the center of the sample. Closer gives more counts (inverse square law) but collides more easily with other parts. Drag the detector in the top view to change it.',
                        o: 'Sample → detector (mm)'
                    },
                    {
                        k: 'd.az',
                        l: 'Azimuth',
                        u: '°',
                        min: -360,
                        o: 'Azimuth (deg)'
                    }
                ]
            },
            { t: 'd', k: 'solid' },
            {
                k: 'd.housing',
                t: 'bool',
                l: 'Housing',
                desc: 'Al housing + W liner + Be window, blocking stray radiation from the sides.',
                o: 'Enable detector housing'
            }
        ],
        adv: [
            {
                t: 'row',
                f: [
                    {
                        k: 'd.name',
                        t: 'text',
                        l: 'Detector name',
                        o: 'Detector name'
                    },
                    {
                        k: 'd.shape',
                        t: 'sel',
                        l: 'Shape',
                        opts: [['circ', 'Circle'], ['rect', 'Rectangle']],
                        o: 'Shape'
                    },
                    {
                        k: 'd.elev',
                        l: 'Elevation',
                        u: '°',
                        min: 0,
                        max: 180,
                        h: 'Preview convention: 90° is horizontal; confirm the backend convention.',
                        o: 'Elevation (deg)'
                    }
                ]
            },
            { t: 'sub', l: 'Housing', when: hous },
            {
                t: 'row',
                when: hous,
                f: [
                    {
                        k: 'd.ap',
                        l: 'Aperture radius',
                        u: 'mm',
                        o: 'Aperture radius (mm)'
                    },
                    {
                        k: 'd.clr',
                        l: 'Detector clearance',
                        u: 'mm',
                        o: 'Detector clearance (mm)'
                    },
                    {
                        k: 'd.wall',
                        l: 'Housing wall',
                        u: 'mm',
                        o: 'Housing wall (mm)'
                    },
                    {
                        k: 'd.cav',
                        l: 'Liner wall',
                        u: 'mm',
                        o: 'Cavity wall (mm)'
                    }
                ]
            },
            {
                t: 'row',
                when: hous,
                f: [
                    {
                        k: 'd.hmat',
                        t: 'text',
                        l: 'Housing material',
                        o: 'Housing material'
                    },
                    {
                        k: 'd.cmat',
                        t: 'text',
                        l: 'Liner material',
                        o: 'Cavity wall material'
                    },
                    {
                        k: 'd.inner',
                        t: 'text',
                        l: 'Cavity medium',
                        o: 'Inner cavity medium'
                    }
                ]
            },
            {
                t: 'row',
                when: hous,
                f: [
                    {
                        k: 'd.wmat',
                        t: 'text',
                        l: 'Window material',
                        o: 'Housing window material'
                    },
                    {
                        k: 'd.wt',
                        l: 'Window thickness',
                        u: 'µm',
                        o: 'Housing window thickness (mm)'
                    }
                ]
            },
            {
                k: 'd.parts',
                t: 'list',
                l: 'Collimators, masks and filters',
                addl: 'Add part',
                empty: 'No extra parts.',
                h: 'The original UI spreads these over 3 tabs and 6 tables; here they are one list, told apart by “Type”. Masks need the housing enabled.',
                o: 'Internal masks / Filters / Collimators'
            }
        ]
    },
    {
        id: 'run',
        n: 'Run',
        lead: 'Pick the statistics and start with one click: compiling, cluster submission and the run happen automatically, in order.',
        basic: [
            {
                k: 'r.name',
                t: 'text',
                l: 'Run name',
                h: 'Used as the results folder name; a suffix is added if the name is taken.',
                o: 'Run name'
            },
            {
                k: 'r.preset',
                t: 'seg',
                l: 'Statistics',
                opts: [['1e4', 'Quick'], ['1e5', 'Standard'], ['1e6', 'Precise']],
                h: 'More events give a smoother spectrum but take more time and quota. Check the geometry with a quick preview first, then run Standard.',
                o: 'Beam-on events'
            },
            { t: 'd', k: 'preset' },
            { t: 'd', k: 'phys' }
        ],
        adv: [
            {
                k: 'r.seed',
                l: 'Random seed',
                step: 1,
                h: 'The same parameters and seed give identical results; change it for an independent statistical sample.',
                o: 'Random seed'
            },
            { t: 'sub', l: 'Physics processes' },
            {
                t: 'chks',
                h: 'Usually keep the defaults: fluorescence and Auger on. PIXE is only needed when exciting with charged particles such as protons.',
                items: [
                    { k: 'p.fluo', l: 'Fluorescence' },
                    { k: 'p.auger', l: 'Auger electrons' },
                    { k: 'p.pixe', l: 'PIXE (particle-induced X-rays)' },
                    { k: 'p.bias', l: 'Interaction biasing' },
                    { k: 'p.split', l: 'Secondary splitting' },
                    { k: 'p.ign', l: 'Ignore production cuts' }
                ]
            },
            {
                t: 'row',
                f: [
                    {
                        k: 'p.ds',
                        t: 'sel',
                        l: 'Fluorescence dataset',
                        opts: [['ANSTO', 'ANSTO'], ['Bearden', 'Bearden'], ['Livermore', 'Livermore']],
                        h: 'The original UI only shows ANSTO; confirm the other options with the backend.',
                        o: 'Fluorescence dataset'
                    },
                    {
                        k: 'p.emax',
                        l: 'Max energy',
                        u: 'keV',
                        o: 'Maximum energy (keV)'
                    }
                ]
            },
            { t: 'sub', l: 'Biasing factors' },
            {
                t: 'row',
                f: [
                    {
                        k: 'p.fpe',
                        l: 'Photoelectric',
                        u: '×',
                        h: 'Multiplies the probability of that process and compensates with weights: same expected value, fewer events needed.',
                        o: 'Photoelectric factor'
                    },
                    {
                        k: 'p.fco',
                        l: 'Compton',
                        u: '×',
                        o: 'Compton factor'
                    },
                    {
                        k: 'p.fra',
                        l: 'Rayleigh',
                        u: '×',
                        o: 'Rayleigh factor'
                    }
                ]
            },
            { t: 'sub', l: 'Production cuts' },
            {
                t: 'row',
                f: [
                    {
                        k: 'p.ce',
                        l: 'Electron',
                        u: 'mm',
                        h: 'The original UI shows no unit. Geant4 production cuts are usually lengths, so mm is assumed here; confirm with the developers.',
                        o: 'Electron cut'
                    },
                    {
                        k: 'p.cg',
                        l: 'Gamma',
                        u: 'mm',
                        o: 'Gamma cut'
                    },
                    {
                        k: 'p.cp',
                        l: 'Positron',
                        u: 'mm',
                        o: 'Positron cut'
                    },
                    {
                        k: 'p.cpr',
                        l: 'Proton',
                        u: 'mm',
                        o: 'Proton cut'
                    }
                ]
            }
        ]
    },
    { id: 'results', n: 'Results' }
];
const XB = [{
    t: 'row',
    f: [
        {
            k: 'x.live',
            l: 'Live time',
            u: 's',
            h: 'Converts the simulated result to real counts using this time and the tube current.',
            o: 'Live time (s)'
        },
        {
            k: 'x.fwhm',
            l: 'Resolution (FWHM)',
            u: 'eV',
            h: 'Peak width at the reference energy. Silicon drift detectors (SDD) are typically 125–150 eV @ 5.9 keV.',
            o: 'FWHM (eV)'
        }
    ]
}];
const XA = [
    {
        t: 'row',
        f: [
            {
                k: 'x.ref',
                l: 'FWHM reference energy',
                u: 'keV',
                o: 'FWHM reference energy (keV)'
            },
            {
                k: 'x.pu',
                l: 'Pile-up window',
                u: 'µs',
                h: 'Two photons arriving closer together than this are recorded as one “sum peak”.',
                o: 'Pile-up window (µs)'
            },
            {
                k: 'x.gain',
                min: .001,
                l: 'Gain',
                u: 'keV/ch',
                o: 'Gain (keV/channel)'
            }
        ]
    },
    {
        t: 'row',
        f: [
            {
                k: 'x.zero',
                l: 'Zero offset',
                u: 'keV',
                min: -1,
                o: 'Zero offset (keV)'
            },
            { k: 'x.fano', l: 'Fano factor', o: 'Fano factor' },
            {
                k: 'x.pair',
                l: 'Pair creation energy',
                u: 'eV',
                o: 'Pair creation energy (eV)'
            }
        ]
    },
    {
        t: 'row',
        f: [
            {
                k: 'x.ch',
                min: 1,
                l: 'MCA channels',
                step: 1,
                o: 'MCA channels'
            },
            {
                k: 'x.chunk',
                min: 1,
                l: 'Chunk size',
                step: 1,
                h: 'Backend batching parameter; affects speed only, not results.',
                o: 'Chunk size'
            },
            {
                k: 'x.buckets',
                min: 1,
                l: 'Buckets',
                step: 1,
                o: 'Number of buckets'
            }
        ]
    }
];
const GROUPS = STEPS.filter(s => s.basic);
const EX = [
    {
        n: 'Stainless steel 304',
        p: '40 kV · Al 0.5 mm filter: Cr, Fe and Ni K lines together.',
        v: {
            's.mat': 'SS304',
            's.g4': '',
            't.kv': 40,
            't.filter': 'Al0.5',
            'r.name': 'ss304_40kv'
        }
    },
    {
        n: 'Brass',
        p: '30 kV · no filter: Cu and Zn K lines just 0.6 keV apart.',
        v: {
            's.mat': 'Brass',
            's.g4': '',
            't.kv': 30,
            't.filter': 'none',
            'r.name': 'brass_30kv'
        }
    },
    {
        n: 'Gold jewelry',
        p: '50 kV · Cu 0.1 mm filter: Au L lines, less W scatter.',
        v: {
            's.mat': 'Au',
            's.g4': '',
            't.kv': 50,
            't.filter': 'Cu0.1',
            'r.name': 'au_50kv'
        }
    }
];
const IC = {
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.6v.4"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5"/>',
    chev: '<path d="M6 9l6 6 6-6"/>',
    reset: '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3.5 4v5h5"/>',
    play: '<path d="M7 4.5v15l12-7.5z" fill="currentColor" stroke="none"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2.5 12h2M19.5 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    mon: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    sliders: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    chart: '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-6"/>',
    upload: '<path d="M12 15V4M7 9l5-5 5 5"/><path d="M4 20h16"/>',
    load: '<path d="M12 4v11M7 10l5 5 5-5"/><path d="M5 20h14"/>',
    copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    code: '<path d="M8 6l-6 6 6 6M16 6l6 6-6 6"/>',
    cube: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>',
    logo: '<circle cx="12" cy="12" r="2.5"/><path d="M12 3v3.5M12 17.5V21M3 12h3.5M17.5 12H21M5.6 5.6l2.5 2.5M15.9 15.9l2.5 2.5M5.6 18.4l2.5-2.5M15.9 8.1l2.5-2.5"/>'
};
Object.assign(IC, {
    flask: '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.7 3h10.6a2 2 0 0 0 1.7-3l-5-9V3"/><path d="M7.5 15h9"/>',
    hist: '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3.5 4v5h5"/><path d="M12 8v4l3 2"/>',
    layers: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    zap: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
    target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>',
    play2: '<path d="M8 5v14l11-7z"/>'
});
IC.ext = '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>';
const GI = {
    sample: 'layers',
    tube: 'zap',
    detector: 'target',
    run: 'play2'
};
const ic = (n, s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[n]}</svg>`;

let S, RUN = null, SIDE = false, SAVED = 'Changes save automatically', tt;
const KEY = 'xrf-react-preview-v1';
const get = k => {
    const [a, b] = k.split('.');
    return S[a][b]
};
const set = (k, v) => {
    const [a, b] = k.split('.');
    S[a][b] = MATERIAL_FIELDS.has(k) ? materialId(v) : v
};
const getDef = k => {
    const [a, b] = k.split('.');
    return DEF[a][b]
};
const allMats = () => ({ ...PM, ...S.mats });

function matOf(o) {
    const g = materialId(o.s.g4);
    if (g) {
        const known = Object.values(PM).find(m => m.g === g);
        if (known) return known;
        const m = /^G4_([A-Z][a-z]?)$/.exec(g);
        return {
            n: materialLabel(g),
            g,
            rho: 7,
            comp: m ? { [m[1]]: 1 } : {}
        }
    }
    return ({ ...PM, ...(o.mats || {}) })[o.s.mat] || PM.Fe;
}
const snap = o => clone({
    s: o.s,
    t: o.t,
    d: o.d,
    p: o.p,
    r: o.r,
    mat: matOf(o)
});

function fresh() {
    const o = clone(DEF);
    Object.assign(o, {
        mats: {},
        saved: [],
        view: 'home',
        ui: {
            open: {},
            grp: {
                sample: true,
                tube: false,
                detector: false,
                run: false
            },
            log: false,
            scale: true,
            help: false,
            matEdit: false,
            draft: null,
            focus: null,
            theme: 'system',
            rtab: 'resp'
        }
    });
    return o
}
const compTxt = c => Object.entries(c).map(([e, f]) => e + ' ' + +(f * 100).toFixed(1) + '%').join(' · ') || 'Composition unknown';
const azDiff = (a, b) => {
    const d = ((a - b) % 360 + 360) % 360;
    return d > 180 ? 360 - d : d
};
const CINT = kv => kv * Math.log(kv) - (kv - 1);
const filtT = (c, E) => {
    const f = FILTERS[c.t.filter];
    let v = Math.exp(-MU.Be(E) * c.t.be / 1000);
    if (f) v *= Math.exp(-MU[f.m](E) * f.t);
    return v
};
const tubeSpec = (c, E) => E > 0 && E < c.t.kv ? (c.t.kv - E) / E * filtT(c, E) : 0;

const shellOf = el => EL[el][2][0][0][0];
const exList = m => Object.keys(m.comp).filter(el => EL[el]).map(el => ({ el, edge: EL[el][0], sh: shellOf(el) }));

function checks() {
    const out = [], s = S.s, t = S.t, d = S.d, m = matOf(S), pos = v => typeof v === 'number' && v > 0;
    if (!(pos(s.t) && (rect() ? pos(s.w) && pos(s.h) : pos(s.r)))) out.push({ lv: 'err', st: 'sample', tx: 'Sample size and thickness must be greater than 0' });
    const materialInputs = [
        ['sample', 'Sample material override', s.g4],
        ['sample', 'Atmosphere', s.env],
        ['detector', 'Detector material', d.mat],
        ...t.g4f.map((r, i) => ['tube', `Physical filter ${i + 1}`, r.m]),
        ...d.parts.map((r, i) => ['detector', `Detector component ${i + 1}`, r.m])
    ];
    if (d.housing) materialInputs.push(['detector', 'Housing', d.hmat], ['detector', 'Liner', d.cmat], ['detector', 'Cavity medium', d.inner], ['detector', 'Window', d.wmat]);
    for (const [st, label, value] of materialInputs) {
        if (label === 'Sample material override' && !value) continue;
        if (!materialId(value).startsWith('G4_')) out.push({
            lv: 'warn',
            st,
            tx: `${label}: unrecognized Geant4 material name; verify with the backend (${value || 'empty'})`
        });
    }
    const ex = exList(m), ok = ex.filter(e => t.kv > e.edge);
    if (!Object.keys(m.comp).length) out.push({ lv: 'warn', st: 'sample', tx: 'No composition data for this material, so peaks can’t be predicted' });
    else if (!ok.length) out.push({
        lv: 'warn',
        st: 'tube',
        tx: `${t.kv} kV can’t excite any ${m.n} lines; the spectrum will only show scatter`
    });
    else out.push({ lv: 'ok', st: 'tube', tx: `${t.kv} kV excites ${ok.map(e => e.el + ' ' + e.sh).join(', ')} lines` });
    if (t.dist <= t.win) out.push({
        lv: 'err',
        st: 'tube',
        tx: `Tube too close: at ${t.dist} mm its window would reach the sample. Move it farther out`
    });
    if (t.coll >= t.win) out.push({ lv: 'err', st: 'tube', tx: 'The virtual collimator must sit between the window and the sample' });
    const dz = separation(t, d);
    if (dz < 20) out.push({
        lv: 'warn',
        st: 'detector',
        tx: `Tube and detector directions differ by only ${Math.round(dz)}°; they may block each other`
    });
    else out.push({
        lv: 'ok',
        st: 'detector',
        tx: `Preview scattering angle ${Math.round(180 - dz)}°; estimated detector solid-angle fraction ${(Math.PI * d.r ** 2 / d.dist ** 2 / (4 * Math.PI) * 100).toFixed(2)}%`
    });
    if (d.parts.some(p => p.kind === 'mask') && !d.housing) out.push({ lv: 'err', st: 'detector', tx: 'Masks need the detector housing enabled' });
    const need = Math.ceil(2 * Math.max(t.dist, d.dist + d.t + (d.housing ? d.clr + d.wall + d.cav : 0)) + 20);
    if (Math.min(s.wx, s.wy, s.wz) < need) out.push({ lv: 'err', st: 'sample', tx: `World too small: needs at least ${need} mm (Sample › Advanced settings)` });
    else out.push({ lv: 'ok', st: 'sample', tx: `The ${s.wx} mm world fits every part` });
    
    return out;
}
const chkLi = c => `<li class="${c.lv === 'ok' ? '' : 'w'}">${c.lv === 'ok' ? esc(c.tx) : `<button type="button" class="lnk" data-goto="${c.st}">${esc(c.tx)}</button>`}</li>`;

const sumTxt = () => {
    const s = S.ui.draft.comp.reduce((a, r) => a + (+r[1] || 0), 0);
    return Math.abs(s - 1) < 1e-3 ? '<span class="okt">Total 1.000 ✓</span>' : `<span class="bad">Total ${s.toFixed(3)}, ${s < 1 ? (1 - s).toFixed(3) + ' short' : (s - 1).toFixed(3) + ' over'}</span> · <button type="button" class="lnk" data-drnorm>Normalize</button>`
};
const DV = {
    matinfo: () => {
        const m = matOf(S);
        return S.s.g4 ? `Using Geant4 material <code>${esc(materialLabel(S.s.g4))}</code> (set in Advanced settings)` : `Density ${m.rho} g/cm³ · ${esc(compTxt(m.comp))}${m.g ? ` · Geant4 material` : ' · custom material'}${S.mats[S.s.mat] ? ` · <button type="button" class="lnk" data-mdel="${esc(S.s.mat)}">Delete this material</button>` : ''}`
    },
    exc: () => {
        const kv = S.t.kv, ex = exList(matOf(S));
        if (!ex.length) return 'No composition data, so excitation can’t be checked.';
        const ok = ex.filter(e => kv > e.edge), no = ex.filter(e => kv <= e.edge);
        return (ok.length ? 'Excites ' + ok.map(e => `<b>${e.el} ${e.sh} lines</b> (edge ${e.edge} keV; voltage is ${(kv / e.edge).toFixed(1)}× the edge)`).join('; ') : '') + (no.length ? `<span class="bad">${ok.length ? '; c' : 'C'}an’t excite ${no.map(e => `${e.el} ${e.sh} lines (need more than ${e.edge} kV)`).join(', ')}</span>` : '')
    },
    filt: () => {
        const c = snap(S), kv = c.t.kv;
        let a = 0, b = 0, ea = 0, eb = 0;
        for (let E = 1; E < kv; E += .05) {
            const u = (kv - E) / E * Math.exp(-MU.Be(E) * c.t.be / 1000), f = tubeSpec(c, E);
            a += u;
            b += f;
            ea += u * E;
            eb += f * E
        }
        const F = FILTERS[c.t.filter];
        return F ? `The ${F.n} filter blocks <b>${Math.round((1 - b / a) * 100)}%</b> of photons (mostly below 10 keV), raising the mean energy from ${(ea / a).toFixed(1)} to ${(eb / b).toFixed(1)} keV.` : `No filter: mean photon energy ${(ea / a).toFixed(1)} keV. The strong low-energy part raises the background.`
    },
    solid: () => {
        const d = S.d, om = Math.PI * d.r ** 2 / d.dist ** 2;
        return `Detector area <b>${(Math.PI * d.r ** 2).toFixed(1)} mm²</b> · solid angle ${om.toFixed(3)} sr, collecting <b>${(om / (4 * Math.PI) * 100).toFixed(2)}%</b> of the fluorescence the sample emits`
    },
    phys: () => {
        const n = Object.keys(DEF.p).filter(k => S.p[k] !== DEF.p[k]).length;
        return n ? `Physics: <b class="chg">${n} customized</b> · <button type="button" class="lnk" data-rec>Restore recommended</button>` : 'Physics: recommended (fluorescence + Auger, photoelectric / Compton / Rayleigh biasing ×10). Usually no need to change; adjust under Advanced settings.'
    },
    preset: () => {
        const p = PRESETS[S.r.preset];
        return `<b>${evTxt(p.ev)}</b> · about ${p.min} min · ${({ '1e4': 'check the geometry first', '1e5': 'everyday use', '1e6': 'final reports' })[S.r.preset]}`
    },
    sum: () => {
        const m = matOf(S), F0 = FILTERS[S.t.filter];
        return `A ${S.t.kv} kV ${N_AN[S.t.anode]}-anode tube${F0 ? ` (${F0.n} filter)` : ''} irradiates a ${S.s.t} mm thick <b>${esc(m.n)}</b> sample; a ${N_DET[S.d.mat] || materialLabel(S.d.mat)} detector ${S.d.dist} mm away collects the fluorescence, in ${N_ENV[S.s.env] || materialLabel(S.s.env)}.`
    },
    chk: () => checks().map(chkLi).join(''),
    pill: () => {

    const errors = checks().filter(
        c => c.lv === 'err'
    ).length;

    if (RUN) {
        return `<span class="pill run">
            ${esc(runLabel())}
        </span>`;
    }

    if (errors) {
        return `<span class="pill bad">
            ${errors} to fix
        </span>`;
    }

    return `<span class="pill ok">
        ${esc(runMessage)}
    </span>`;
},

prog: () => {

    if (!RUN) return '';

    return `
        <div class="ph">

            <b>${esc(RUN.name)}</b>

            <span class="dv">
                Job: ${esc(RUN.job ?? 'Awaiting submission')}
            </span>

            <span>${esc(runLabel())}</span>

            <button
                type="button"
                class="btn sm"
                data-cancel
                ${!RUN.job || RUN.canceling || RUN.cancelRequested
                    ? 'disabled'
                    : ''}
            >
                Cancel simulation
            </button>

        </div>

        ${RUN.p === null ? '' : `
            <div class="bar">
                <b style="width:${RUN.p}%"></b>
            </div>
        `}
    `;
},
    saved: () => S.saved.length ? S.saved.map((s, i) => `<button type="button" class="chip" data-svload="${i}">${esc(s.name)}</button>`).join('') : '<span class="dv">No saved parameter sets yet.</span>'
};
const cnt = v => v >= 1e9 ? +(v / 1e9).toFixed(2) + 'B' : v >= 1e6 ? +(v / 1e6).toFixed(2) + 'M' : v >= 1e4 ? +(v / 1e3).toFixed(1) + 'k' : v >= 10 ? String(Math.round(v)) : String(+(+v).toFixed(2));

const X = {
    mat: () => {
        const cm = S.s.g4 ? '' : S.s.mat, E = Object.entries(PM), op = (k, m) => `<option value="${esc(k)}"${k === cm ? ' selected' : ''}>${esc(m.s && !m.n.endsWith(m.s) ? m.s + ' · ' + m.n : m.n)}</option>`;
        let h = `<div class="f"><div class="lab"><label for="f-mat">Material</label><button type="button" class="q" data-q aria-label="Help: Material">${ic('info', 14)}</button></div><div class="mrow"><div class="inp sel"><select id="f-mat" data-matsel>${S.s.g4 ? `<option value="" selected>Geant4: ${esc(materialLabel(S.s.g4))}</option>` : ''}<optgroup label="Elements">${E.filter(([, m]) => m.g).map(([k, m]) => op(k, m)).join('')}</optgroup><optgroup label="Alloys">${E.filter(([, m]) => !m.g).map(([k, m]) => op(k, m)).join('')}</optgroup>${Object.keys(S.mats).length ? `<optgroup label="Custom">${Object.entries(S.mats).map(([k, m]) => op(k, m)).join('')}</optgroup>` : ''}</select></div><button type="button" class="ib bd" data-medit aria-label="New custom material" title="New custom material">${ic('plus')}</button></div><p class="dv" data-d="matinfo">${DV.matinfo()}</p><div class="hint">Decides which elements’ fluorescence peaks appear. If yours isn’t listed, click + to define it by mass fraction and reuse it later.<br>Original field: <code>Material type / Geant4 Material</code></div></div>`;
        if (S.ui.matEdit) {
            const d = S.ui.draft;
            h += `<div class="draft"><b>New custom material</b><div class="row"><div class="f"><div class="lab"><label for="dr-n">Name</label></div><div class="inp"><input id="dr-n" data-dr="name" value="${esc(d.name)}" placeholder="e.g. FeCu alloy"></div></div><div class="f"><div class="lab"><label for="dr-r">Density <span class="u">(g/cm³)</span></label></div><div class="inp"><input id="dr-r" type="number" step="any" min="0" data-dr="rho" value="${d.rho}"></div></div></div><div class="lab"><span>Composition (mass fraction)</span></div><div class="lst">${d.comp.map((r, i) => `<div class="lr"><label>Element<input data-dc="${i}" data-c="0" value="${esc(r[0])}" maxlength="2" placeholder="Fe"></label><label>Mass fraction<input type="number" step="any" min="0" max="1" data-dc="${i}" data-c="1" value="${r[1]}"></label><button type="button" class="x" data-drdel="${i}" aria-label="Delete row">${ic('x', 14)}</button></div>`).join('')}</div><button type="button" class="addb" data-dradd>+ Add element</button><p class="dv" id="drSum">${sumTxt()}</p><div class="nav2"><button type="button" class="btn pri sm" data-drsave>Save material</button><button type="button" class="btn sm" data-drcancel>Cancel</button></div></div>`
        }
        return h
    }
};

const flat = a => a.flatMap(f => f.t === 'row' ? f.f : f.t === 'chks' ? f.items : [f]).filter(f => f.k && !['d', 'x', 'sub'].includes(f.t));

function advTxt(adv) {
    const fs = flat(adv), ch = fs.filter(f => {
        const v = get(f.k);
        return Array.isArray(v) ? v.length > 0 : v !== getDef(f.k)
    }).length;
    return `${fs.length} items${ch ? ` · <b class="chg">${ch} changed</b>` : ''}`
}

const RS = {
    sample: () => `${matOf(S).n} · ${S.s.t} mm`,
    tube: () => `${S.t.kv} kV · ${S.t.anode} anode`,
    detector: () => `${N_DET[S.d.mat] || materialLabel(S.d.mat)} · ${S.d.dist} mm`,
    run: () => RUN
    ? runLabel()
    : `${PRESETS[S.r.preset].n} · ${evTxt(PRESETS[S.r.preset].ev)}`
};
let sidebarRoot, viewRoot, renderVersion = 0;

function Html({ as: Tag = 'span', html, ...props }) {
    return <Tag {...props} dangerouslySetInnerHTML={{ __html: html }} />
}

function Icon({ name, size = 16 }) {
    return <span
        style={{ display: 'inline-flex' }}
        aria-hidden="true"
        dangerouslySetInnerHTML={{ __html: ic(name, size) }}
    />
}

function Field({ f }) {
    if (f.when && !f.when()) return null;
    if (f.t === 'row') return <div className="row">
        {f.f.map((a, i) => <Field key={a.k || i} f={a} />)}
    </div>;
    if (f.t === 'sub') return <div className="sub">
        {f.l}
    </div>;
    if (f.t === 'd') return <Html
        as="p"
        className="dv"
        data-d={f.k}
        html={DV[f.k]()}
    />;
    if (f.t === 'x') return <Html as="div" style={{ display: 'contents' }} html={X[f.k]()} />;
    const hint = (f.h || f.o) ? <div className="hint">
        {f.h}
        {f.h && f.o && <br />}
        {f.o && <>Original field: <code>
            {f.o}
        </code>
        </>}
    </div> : null;
    const q = f.h ? <button
        type="button"
        className="q"
        data-q=""
        aria-label={'Help: ' + (f.l || 'this group')}
    >
        <Icon name="info" size={14} />
    </button> : null;
    const label = <>
        {f.l}
        {f.u && <> <span className="u">({f.u})</span>
        </>}
    </>;
    if (f.t === 'chks') return <div className="f">
        <div className="chks">
            {f.items.map(i => <label key={i.k} className="ck">
                <input type="checkbox" data-k={i.k} defaultChecked={get(i.k)} />
                {i.l}
            </label>)}
        </div>
        {q && <div className="lab">
            <span>About these switches</span>
            {q}
        </div>}
        {hint}
    </div>;
    const v = get(f.k), id = 'f-' + f.k.replace('.', '-');
    if (f.t === 'bool') return <div className="f">
        <label className="sw">
            <span className="tx">
                <b>
                    {f.l}
                </b>
                <span>
                    {f.desc || ''}
                </span>
            </span>
            <input
                type="checkbox"
                role="switch"
                id={id}
                data-k={f.k}
                defaultChecked={v}
            />
        </label>
        {hint}
    </div>;
    let body;
    if (f.t === 'seg') body = <div className="seg" role="group" aria-label={f.l}>
        {f.opts.map(([k, n]) => <button
            key={k}
            type="button"
            data-set={f.k}
            data-v={k}
            aria-pressed={v === k}
        >
            {n}
        </button>)}
    </div>;
    else if (f.t === 'sel') body = <div className="inp sel">
        <select id={id} data-k={f.k} defaultValue={v}>
            {f.opts.map(([k, n]) => <option key={k} value={k}>
                {n}
            </option>)}
        </select>
    </div>;
    else if (f.t === 'text') body = <div className="inp">
        <input
            id={id}
            data-k={f.k}
            defaultValue={MATERIAL_FIELDS.has(f.k) ? materialLabel(v) : v}
            list={MATERIAL_FIELDS.has(f.k) ? "g4-material-options" : undefined}
            placeholder={f.ph}
            autoComplete="off"
        />
    </div>;
    else if (f.t === 'file') body = <label className="up">
        <input
            type="file"
            id={id}
            data-file={f.k}
            accept=".csv,.txt,.dat"
        />
        <Icon name="upload" size={14} />
        <span>
            {v ? v + ' · click to replace' : 'Upload file (CSV / TXT / DAT)'}
        </span>
    </label>;
    else if (f.t === 'list') body = <>
        <div className="lst">
            {v.length ? v.map((r, i) => <div className="lr" key={i}>
                {LISTCOLS[f.k].map(([c, l, ty, o]) => <label key={c}>
                    {l}
                    {ty === 'sel' ? <select
                        data-li={f.k}
                        data-i={i}
                        data-c={c}
                        defaultValue={r[c]}
                    >
                        {o.map(([a, b]) => <option key={a} value={a}>
                            {b}
                        </option>)}
                    </select> : <input
                        type={ty === 'num' ? 'number' : 'text'}
                        step={ty === 'num' ? 'any' : undefined}
                        min={ty === 'num' ? 0 : undefined}
                        data-li={f.k}
                        data-i={i}
                        data-c={c}
                        list={c === 'm' ? "g4-material-options" : undefined}
                        defaultValue={c === 'm' ? materialLabel(r[c]) : r[c]}
                    />}
                </label>)}
                <button
                    type="button"
                    className="x"
                    data-del={f.k}
                    data-i={i}
                    aria-label="Delete row"
                >
                    <Icon name="x" size={14} />
                </button>
            </div>) : <div className="empty">
                {f.empty}
            </div>}
        </div>
        <button type="button" className="addb" data-add={f.k}>+ {f.addl}
        </button>
    </>;
    else if (f.t === 'range') body = <div className="rng">
        <input
            type="range"
            aria-label={f.l}
            min={f.min}
            max={f.max}
            step={f.step}
            data-k={f.k}
            defaultValue={v}
            style={{ '--p': (v - f.min) / (f.max - f.min) * 100 + '%' }}
        />
        <div className="inp">
            <input
                id={id}
                type="number"
                min={f.min}
                max={f.max}
                step={f.step}
                data-k={f.k}
                defaultValue={v}
            />
        </div>
    </div>;
    else body = <div className="inp">
        <input
            id={id}
            type="number"
            inputMode="decimal"
            required={f.k.startsWith('x.')}
            step={f.step || 'any'}
            min={f.min ?? 0}
            max={f.max}
            data-k={f.k}
            defaultValue={v}
        />
    </div>;
    return <div className="f">
        <div className="lab">
            {f.t === 'seg' || f.t === 'list' ? <span>
                {label}
            </span> : <label htmlFor={id}>
                {label}
            </label>}
            {q}
        </div>
        {body}
        {hint}
    </div>;
}

function Fields({ items }) {
    return items.map((f, i) => <Field key={f.k || i} f={f} />)
}

function Advanced({ id, items }) {
    return <details className="adv" data-adv={id} open={!!S.ui.open[id]}>
        <summary>
            <Icon name="chev" size={12} />Advanced settings <Html data-advc={id} html={advTxt(items)} />
        </summary>
        <div className="advb">
            <Fields items={items} />
        </div>
    </details>
}

function ParameterGroup({ g, cs }) {
    const open = S.ui.grp[g.id] !== false, bad = cs.some(c => c.st === g.id && c.lv === 'err');
    return <section className={'grp' + (S.ui.focus === g.id ? ' on' : '')} data-g={g.id}>
        <button
            type="button"
            className="gh"
            data-grp={g.id}
            aria-expanded={open}
            aria-controls={'gb-' + g.id}
        >
            <span className="gi">
                <Icon name={GI[g.id]} size={14} />
            </span>
            <span className="gt">
                {g.n}
            </span>
            <i
                className="dot"
                data-dot={g.id}
                title="Has issues to fix"
                hidden={!bad}
            />
            <span className="gs" data-rs={g.id}>
                {RS[g.id]()}
            </span>
            <Icon name="chev" size={14} />
        </button>
        <div className="gb" id={'gb-' + g.id} hidden={!open}>
            <Fields items={g.basic} />
            <Advanced id={g.id} items={g.adv} />
        </div>
    </section>
}

function ParameterPanel() {
    const cs = checks();
    return <>
        <MaterialSuggestions />
        {GROUPS.map(g => <ParameterGroup key={g.id} g={g} cs={cs} />)}
        <p className="foot">Changes are saved automatically on this device.</p>
    </>
}

function renderSide() {
    const sb = $('#side'), top = sb.scrollTop;
    sidebarRoot ||= createRoot(sb);
    flushSync(() => sidebarRoot.render(<ParameterPanel key={++renderVersion} />));
    sb.scrollTop = top;
}
function renderFoot() {

    const errors = checks().filter(
        c => c.lv === 'err'
    );

    const status = $('#rstat');

    if (RUN) {

        status.innerHTML = `
            <span class="pdot run"></span>
            ${esc(runLabel())}
        `;

    } else if (errors.length) {

        status.innerHTML = `
            <span class="pdot bad"></span>

            <button
                type="button"
                class="lnk"
                data-goto="${errors[0].st}"
            >
                ${errors.length} to fix:
                ${esc(errors[0].tx)}
            </button>
        `;

    } else {

        status.textContent = runMessage;
    }


    for (const button of [
        $('#runBtn'),
        $('#runBtn2')
    ]) {

        button.disabled =
            !jobSyncReady ||
            !!RUN ||
            errors.length > 0;

        button.innerHTML = RUN
            ? esc(runLabel())
            : `${ic('play', 13)}Run`;
    }
}

function Navigation({ count }) {
    return <nav className="seg tabs" aria-label="View">
        {[['setup', 'Setup'], ['results', 'Results']].map(([k, n]) => <a key={k} href={'#' + k} aria-current={S.view === k ? 'page' : undefined}>
            {n}
            {k === 'results' && <> <span className="n" id="nRuns">
                {count}
            </span>
            </>}
        </a>)}
    </nav>
}

function ThemeSelector() {
    const t = S.ui.theme || 'system';
    return <div className="themerow">
        <span>Theme</span>
        <div className="seg" role="group" aria-label="Theme">
            {[['light', 'sun', 'Light'], ['system', 'mon', 'System'], ['dark', 'moon', 'Dark']].map(([k, i, n]) => <button
                key={k}
                type="button"
                data-theme-set={k}
                aria-pressed={t === k}
            >
                <Icon name={i} size={14} />
                {n}
            </button>)}
        </div>
    </div>
}

function HomePage() {
    return <div className="vw welcome">
        <div className="wi">
            <div className="hero">
                <div className="ht">
                    <h1>Simulate X-ray fluorescence spectra</h1>
                    <ThemeSelector />
                </div>
                <p className="lead">Configure the sample, tube and detector, then submit a simulation to the cluster. In Results, apply detector noise to a completed run to generate its spectrum.</p>
                <ol className="flow" aria-label="Workflow">
                    {['Sample', 'X-ray tube', 'Detector', 'Run', 'Detector response'].map(n => <li key={n}>
                        <b>
                            {n}
                        </b>
                    </li>)}
                </ol>
            </div>
            <div className="sec">Quick start</div>
            <div className="grid3">
                {[
                    ['sample', 'Choose a sample', 'Material, size and atmosphere.'],
                    ['tube', 'Tube and detector', 'Voltage, filter and detector position.'],
                    ['run', 'Run', 'Pick the statistics and click Run.']
                ].map(([g, t, p], i) => <button
                    key={g}
                    type="button"
                    className="cd"
                    data-goto={g}
                >
                    <span className="t">
                        <span className="num">
                            {i + 1}
                        </span>
                        {t}
                    </span>
                    <p>
                        {p}
                    </p>
                </button>)}
            </div>
            <div className="wcols">
                <div>
                    <div className="sec">Examples</div>
                    <div className="stack">
                        {EX.map((e, i) => <button
                            key={e.n}
                            type="button"
                            className="cd r2"
                            data-ex={i}
                        >
                            <span className="ico">
                                <Icon name="flask" />
                            </span>
                            <span className="tx">
                                <span className="t">
                                    {e.n}
                                </span>
                                <p>
                                    {e.p}
                                </p>
                            </span>
                            <span className="go" title="Load these parameters">
                                <Icon name="load" size={15} />
                            </span>
                        </button>)}
                    </div>
                </div>
                <div>
                    <div className="sec">Settings and results</div>
                    <div className="stack">
                        <label className="cd r2 upl">
                            <input type="file" accept=".json,application/json" id="impFile" />
                            <span className="ico">
                                <Icon name="upload" />
                            </span>
                            <span className="tx">
                                <span className="t">Import config.json</span>
                                <p>Load parameters from an earlier preview.</p>
                            </span>
                        </label>
                        <a className="cd r2" href="#results">
                            <span className="ico"><Icon name="hist" /></span>
                            <span className="tx">
                                <span className="t">View results</span>
                                <p>Browse completed runs and detector spectra.</p>
                            </span>
                        </a>
                        <button type="button" className="cd r2" data-exp="">
                            <span className="ico">
                                <Icon name="code" />
                            </span>
                            <span className="tx">
                                <span className="t">Copy current config.json</span>
                                <p>Illustrative configuration; not validated by the backend.</p>
                            </span>
                        </button>
                    </div>
                </div>
            </div>
        </div>
    </div>
}

function SetupPage({ count }) {
    return <div className="vw sv">
        <div className="vh">
            <h1 className="sr">Setup</h1>
            <Navigation count={count} />
            <Html data-d="pill" html={DV.pill()} />
        </div>
        <div className="sgrid">
            <div className="cd fx dialc">
                <div className="ch">
                    <span className="cht">
                        <b>3D setup preview</b>
                    </span>
                    <span className="cap">Interactive geometry · schematic preview</span>
                </div>
                <Geometry3D readModel={readGeometry} update={updateGeometry} choose={chooseGeometry} />
            </div>
            <div className="cd info">
                <Html
                    as="p"
                    className="sum"
                    data-d="sum"
                    html={DV.sum()}
                />
                <Html
                    as="ul"
                    className="chk"
                    data-d="chk"
                    html={DV.chk()}
                />
            </div>
            {S.t.src === 'spekpy' ? <div className="cd fx">
                <div className="ch">
                    <b>Illustrative tube spectrum</b>
                    <span className="legend">
                        <span>
                            <i style={{ background: 'var(--acc)' }} />Approximate spectrum (filtered)</span>
                        <span>
                            <i className="dash" />Sample absorption edges</span>
                    </span>
                </div>
                <div className="fig small">
                    <svg id="tubeSvg" role="img" aria-label="Illustrative X-ray tube spectrum" />
                </div>
                <Html
                    as="p"
                    className="dv"
                    data-d="filt"
                    html={DV.filt()}
                />
            </div> : <div className="cd ctr">
                <Icon name="upload" size={20} />
                <b>Using the uploaded tube spectrum</b>
                <p className="dv">
                    {S.t.file || 'No file selected yet'} · the preview does not parse the file</p>
            </div>}
        </div>
    </div>
}
function DetectorResponse({ run, results, noise, version }) {
    const [error, setError] = useState('');
    const [name, setName] = useState('');
    const spectra = results.data ?? [];
    const names = new Set(spectra.map(item => item.name));
    let number = spectra.length + 1;
    while (names.has('spectrum_' + number)) number++;
    const suggestedName = 'spectrum_' + number;
    const disabled = noise.busy || results.loading;

    function submit(event) {
        event.preventDefault();
        if (disabled) return;
        try {
            const current = event.currentTarget.elements.current.valueAsNumber;
            const request = noiseRequest(run.simulation_id, name || suggestedName, current, S.x);
            if (names.has(request.file_name)) {
                throw new Error('Choose a different name to keep the existing spectrum.');
            }
            setError('');
            void noise.submit(request);
        } catch (error) {
            setError(error.message);
        }
    }

    return <>
        <form className="noise-form" onSubmit={submit}>
            <p className="dv">Create a spectrum for {run.file_name}. Each submission uses cluster quota.</p>
            <div className="row">
                <label className="f">
                    <span className="lab">Spectrum name</span>
                    <span className="inp">
                        <input value={name} onChange={e => setName(e.target.value)}
                            maxLength={100} placeholder={suggestedName} />
                    </span>
                </label>
                <label className="f">
                    <span className="lab">Current (mA)</span>
                    <span className="inp">
                        <input name="current" type="number" step="any" min="0" required
                            defaultValue={run.config?.xray_tube?.current_ma ?? ''} />
                    </span>
                </label>
            </div>
            <div key={version} className="noise-fields">
                <Fields items={XB} />
                <Advanced id="resp" items={XA} />
            </div>
            {error && <p className="dv request-error" role="alert">{error}</p>}
            <button type="submit" className="btn pri" disabled={disabled}>
                Apply detector noise
            </button>
        </form>
        <div className="saverow">
            <div className="inp">
                <input id="svName" placeholder="Name this parameter set" aria-label="Parameter set name" />
            </div>
            <button type="button" className="btn" data-svsave="">Save</button>
        </div>
        <Html as="div" className="chips" data-d="saved" html={DV.saved()} />
    </>;
}

function ConfigView({ label, config }) {
    const json = JSON.stringify(config, null, 2);
    return <>
        <div className="ch">
            <b>{label}</b>
            <button type="button" className="btn sm" onClick={() => copy(json)}>
                <Icon name="copy" size={14} />Copy
            </button>
        </div>
        <pre>{json}</pre>
    </>;
}

function downloadResult(run, spectrum) {
    const json = JSON.stringify({ simulation: run, result: spectrum.item }, null, 2);
    const file = new Blob([json], { type: 'application/json' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(file);
    link.download = `${run.simulation_id}-${spectrum.name}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function SpectrumChart({ spectrum, measured, scale }) {
    const svg = useRef(null);
    const [log, setLog] = useState(S.ui.log);
    const [showBefore, setShowBefore] = useState(false);
    useEffect(() => {
        const { xs, ys, xmin, xmax, total } = spectrum;
        const series = [{ xs, ys, col: 'var(--acc)', fill: 1 }];
        if (showBefore && spectrum.before) {
            series.push({ xs, ys: spectrum.before, col: 'var(--ok)', w: 1.2 });
        }
        if (measured) {
            const sum = measured.ys.reduce((s, count, i) =>
                measured.xs[i] >= xmin && measured.xs[i] <= xmax ? s + count : s, 0);
            series.push({
                xs: measured.xs,
                ys: scale && sum > 0 ? measured.ys.map(v => v * total / sum) : measured.ys,
                col: 'var(--ink)', w: 1.2
            });
        }
        const element = svg.current;
        const draw = () => drawSpec(element, {
            series, xmin, xmax, log, ylab: 'Counts / channel', labels: []
        });
        const observer = new ResizeObserver(draw);
        observer.observe(element);
        return () => observer.disconnect();
    }, [spectrum, measured, scale, log, showBefore]);

    return <FullscreenPanel className="cd fx spectrum-panel" label="Spectrum">{fullscreen => <>
        <div className="ch">
            <div className="legend">
                <span><i style={{ background: 'var(--acc)' }} />{spectrum.name}</span>
                {spectrum.before && <label className="mini">
                    <input type="checkbox" checked={showBefore} onChange={e => setShowBefore(e.target.checked)} />
                    <i style={{ background: 'var(--ok)' }} />Before noise
                </label>}
                {measured && <span><i style={{ background: 'var(--ink)' }} />{measured.name}</span>}
            </div>
            <div className="tools">
                <label className="mini">
                    <input type="checkbox" checked={log} onChange={e => {
                        S.ui.log = e.target.checked;
                        setLog(S.ui.log);
                        save(true);
                    }} />Log scale
                </label>
                <button type="button" className="btn sm" onClick={() => copy(spectrumCsv(spectrum))}>
                    <Icon name="copy" size={14} />Copy CSV
                </button>
                {fullscreen}
            </div>
        </div>
        <div className="fig spec">
            <svg ref={svg} id="specSvg" role="img" aria-label={`Detector spectrum · ${spectrum.name}`} />
        </div>
    </>}</FullscreenPanel>;
}

function RunResults({ run, results, noise, version }) {
    const [tab, setTab] = useState(S.ui.rtab === 'cfg' ? 'cfg' : 'resp');
    const [selected, setSelected] = useState('');
    const [measured, setMeasured] = useState(null);
    const [scale, setScale] = useState(S.ui.scale);
    const spectra = results.data ?? [];
    const finished = noise.finished?.parentId === run.simulation_id ? noise.finished : null;
    useEffect(() => { if (finished) setSelected(finished.name); }, [finished]);
    const spectrum = spectra.find(item => item.name === selected) ?? spectra[0];
    const missing = finished?.name && !noise.busy && !results.loading && results.data &&
        !spectra.some(item => item.name === finished.name);

    async function readMeasured(event) {
        const file = event.target.files[0];
        if (!file) return;
        try {
            const data = parseSpec(await file.text(), spectrum?.config);
            if (data.xs.length < 10) return toast('Not enough data rows: ' + file.name);
            setMeasured({ name: file.name, ...data });
        } catch {
            toast('Unable to read the measured spectrum.');
        }
    }

    return <>
        <div className="vh">
            {spectrum && <div className="inp sel rsel">
                <select aria-label="Choose detector spectrum" value={spectrum.name}
                    onChange={e => setSelected(e.target.value)}>
                    {spectra.map(item => <option key={item.name} value={item.name}>{item.name}</option>)}
                </select>
            </div>}
            <span className="rmeta mono">
                Job #{run.slurm_job_id} · {run.beam_on?.toLocaleString()} events · {duration(run.total_elapsed_time)}
                {run.submitted_at ? ' · ' + new Date(run.submitted_at * 1000).toLocaleString() : ''}
            </span>
            {results.loading && <span className="dv" role="status">Loading spectra…</span>}
        </div>
        {missing && <p className="dv" role="status">
            The job is no longer active. {finished.name} hasn’t appeared in completed spectra yet.
        </p>}
        {spectrum && <div className="figs">
            {[
                [spectrum.total.toLocaleString(), 'Total counts'],
                [spectrum.rate == null ? '—' : cnt(spectrum.rate) + ' cps', 'Count rate'],
                [spectrum.liveTime == null ? '—' : spectrum.liveTime + ' s', 'Live time'],
                [spectrum.xs.length, 'Channels'],
                [cnt(spectrum.maximum), 'Max counts / channel']
            ].map(([value, label]) => <div key={label}><b title={String(value)}>{value}</b><span>{label}</span></div>)}
        </div>}
        <div className="rgrid">
            {spectrum ? <SpectrumChart spectrum={spectrum} measured={measured} scale={scale} /> :
                <div className="cd ctr" role="status">
                    <Icon name="chart" size={22} />
                    {results.error ? <>
                        <b>Couldn’t load spectra</b>
                        <p className="dv">{results.error}</p>
                        <button className="btn sm" onClick={results.refresh}>Retry spectra</button>
                    </> : !results.loading && <>
                        <b>No completed spectra for this simulation</b>
                        <p className="dv">Use the Response tab to apply detector noise.</p>
                    </>}
                </div>}
            <div className="cd rside">
                <div className="seg" role="group" aria-label="Result details">
                    {[['resp', 'Response'], ['meas', 'Measured'], ['cfg', 'Config']].map(([key, label]) =>
                        <button key={key} type="button" aria-pressed={tab === key}
                            onClick={() => { setTab(key); S.ui.rtab = key; save(true); }}>
                            {label}
                        </button>)}
                </div>
                <div className="rbody">
                    <div hidden={tab !== 'resp'}>
                        <DetectorResponse run={run} results={results} noise={noise} version={version} />
                    </div>
                    {tab === 'meas' && <>
                        <label className="up">
                            <input type="file" id="measFile" accept=".csv,.txt,.dat" onChange={readMeasured} />
                            <Icon name="upload" size={14} />
                            <span>{measured ? measured.name + ' · click to replace' : 'Upload measured spectrum'}</span>
                        </label>
                        <p className="dv">Use CSV, TXT or DAT with energy (keV) and counts. A single column uses the detector gain and offset.</p>
                        {measured && <>
                            <label className="mini">
                                <input type="checkbox" checked={scale} onChange={e => {
                                    S.ui.scale = e.target.checked;
                                    setScale(S.ui.scale);
                                    save(true);
                                }} />Scale to simulated total counts
                            </label>
                            <button className="lnk" onClick={() => setMeasured(null)}>Remove measured spectrum</button>
                        </>}
                    </>}
                    {tab === 'cfg' && <>
                        {spectrum && <div className="ch">
                            <button type="button" className="btn sm" onClick={() => downloadResult(run, spectrum)}>
                                Download result JSON
                            </button>
                        </div>}
                        {spectrum?.config && <ConfigView label="Detector response" config={spectrum.config} />}
                        {run.config && <ConfigView label="Simulation" config={run.config} />}
                    </>}
                </div>
            </div>
        </div>
    </>;
}

function ResultsPage({ history, noise, version }) {
    const { runs, run, loading, error, missingJob } = history;
    const results = useSpectra(run?.simulation_id ?? null, noise.finished);

    function refresh() {
        refreshQuota();
        history.refresh();
        if (run) results.refresh();
        if (noise.retry) noise.check();
    }

    return <div className="vw sv results-view">
        <div className="vh">
            <h1 className="sr">Results</h1>
            <Navigation count={runs.length} />
            {run && <div className="inp sel rsel">
                <select id="rselect" aria-label="Choose completed simulation" value={run.simulation_id}
                    onChange={e => history.select(Number(e.target.value))}>
                    {runs.map(r => <option key={r.simulation_id} value={r.simulation_id}>
                        {r.file_name} · #{r.slurm_job_id}
                    </option>)}
                </select>
            </div>}
            <button type="button" className="btn sm sp" disabled={loading} onClick={refresh}>
                {loading ? 'Loading runs…' : 'Refresh results'}
            </button>
        </div>
        {RUN && <Html as="div" className="cd prog" data-d="prog" html={DV.prog()} />}
        {missingJob && <p className="dv" role="status">
            Job {missingJob} is inactive and isn’t listed as completed. Refresh to check again.
        </p>}
        {noise.message && <div className="cd ch" role="status">
            <span>{noise.message}</span>
            {noise.retry && <button className="btn sm" onClick={noise.check}>Check noise job</button>}
        </div>}
        {run ? <RunResults key={run.simulation_id} run={run} results={results} noise={noise} version={version} />
            : <div className="cd ctr" role="status">
                <Icon name="chart" size={22} />
                <b>{error ? 'Couldn’t load completed simulations' :
                    loading ? 'Loading completed simulations…' : 'No completed simulations yet'}</b>
                <p className="dv">{error || (!loading && (RUN
                    ? 'Your simulation will appear here if it completes successfully.'
                    : 'Set parameters in the sidebar, then click Run.'))}</p>
            </div>}
    </div>;
}

function MainView({ view, version }) {
    const history = useCompletedSimulations();
    const noise = useDetectorNoise();
    if (view === 'results') return <ResultsPage history={history} noise={noise} version={version} />;
    if (view === 'setup') return <SetupPage key={version} count={history.runs.length} />;
    return <HomePage key={version} />;
}

function renderMain() {
    viewRoot ||= createRoot($('#view'));
    flushSync(() => viewRoot.render(<MainView view={S.view} version={++renderVersion} />));
    drawGeo();
    drawCharts();
}
const renderAll = () => {
    renderSide();
    renderMain();
    renderFoot()
};

function updDerived() {
    const cs = checks();
    document.querySelectorAll('[data-d]').forEach(n => {
        if (n.dataset.d === 'prog') updProg(n); else n.innerHTML = DV[n.dataset.d]()
    });
    document.querySelectorAll('[data-advc]').forEach(n => {
        const id = n.dataset.advc;
        n.innerHTML = advTxt(id === 'resp' ? XA : GROUPS.find(s => s.id === id).adv)
    });
    document.querySelectorAll('[data-rs]').forEach(n => {
        n.textContent = RS[n.dataset.rs]()
    });
    document.querySelectorAll('[data-dot]').forEach(n => {
        n.hidden = !cs.some(c => c.st === n.dataset.dot && c.lv === 'err')
    });
    renderFoot();
}

const nice = x => {
    if (!(x > 0)) return 1;
    const p = 10 ** Math.floor(Math.log10(x)), f = x / p;
    return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p
};
const tw = s => [...s].reduce((a, c) => a + (c.charCodeAt(0) > 255 ? 13 : 7.4), 8);

function drawSpec(svg, o) {
    const W = svg.clientWidth, H = svg.clientHeight;
    if (!W || !H) return;
    const sm = W < 520, ml = sm ? 46 : 58, mr = 14, mt = o.labels.length ? 40 : 24, mb = 40, pw = W - ml - mr, ph = H - mt - mb;
    let ym = 0;
    for (const s of o.series) for (let i = 0; i < s.xs.length; i++)if (s.xs[i] >= (o.xmin ?? 0) && s.xs[i] <= o.xmax && s.ys[i] > ym) ym = s.ys[i];
    if (!(ym > 0)) ym = 1;
    let Y, yt = [];
    if (o.log) {
        const top = Math.max(1, Math.ceil(Math.log10(ym * 1.6)));
        Y = v => mt + ph * (1 - Math.log10(Math.max(v, 1)) / top);
        for (let k = 0; k <= top; k++)if (!sm || k % 2 === 0 || k === top) yt.push(10 ** k)
    }
    else {
        const st = nice(ym * 1.08 / (sm ? 3 : 5)), top = Math.ceil(ym * 1.08 / st) * st;
        Y = v => mt + ph * (1 - v / top);
        for (let i = 0; i * st <= top * 1.0001; i++)yt.push(i * st)
    }
    const xmin = o.xmin ?? 0;
    const span = o.xmax - xmin;
    const X = e => ml + pw * (e - xmin) / span;
    let g = `<text x="4" y="14" class="tk">${o.ylab}</text>`;
    for (const v of yt) {
        const y = Y(v).toFixed(1);
        g += `<line x1="${ml}" x2="${W - mr}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="${ml - 8}" y="${y}" text-anchor="end" dominant-baseline="middle" class="tk">${cnt(v)}</text>`
    }
    const xs = nice(span / (sm ? 4 : 8));
    for (let i = Math.ceil(xmin / xs); i * xs <= o.xmax + 1e-9; i++) {
        const x = X(i * xs).toFixed(1);
        g += `<line x1="${x}" x2="${x}" y1="${mt + ph}" y2="${mt + ph + 5}" stroke="var(--mute)"/><text x="${x}" y="${mt + ph + 20}" text-anchor="middle" class="tk">${+(i * xs).toFixed(2)}</text>`
    }
    g += `<text x="${W - mr}" y="${H - 2}" text-anchor="end" class="tk">Energy (keV)</text>`;
    let lx = -1e9, row = 0;
    for (const v of (o.vl || []).sort((a, b) => a.e - b.e)) {
        if (v.e >= o.xmax) continue;
        const x = X(v.e);
        row = x - lx < tw(v.tx) + 6 ? row + 1 : 0;
        lx = x;
        g += `<line x1="${x}" x2="${x}" y1="${mt}" y2="${mt + ph}" stroke="var(--ink)" stroke-dasharray="3 4" opacity=".6"/><text x="${x + 5}" y="${mt + 12 + row * 16}" class="tk">${esc(v.tx)}</text>`
    }
    o.series.forEach(s => {
        let d = '', x0 = null, x1 = 0;
        for (let i = 0; i < s.xs.length; i++) {
            const e = s.xs[i];
            if (e < xmin || e > o.xmax) continue;
            const x = X(e);
            if (x0 === null) x0 = x;
            x1 = x;
            d += (d ? 'L' : 'M') + x.toFixed(1) + ' ' + Y(s.ys[i]).toFixed(1)
        }
        if (!d) return;
        if (s.fill) g += `<path d="${d}L${x1.toFixed(1)} ${mt + ph}L${x0.toFixed(1)} ${mt + ph}Z" fill="${s.col}" opacity=".14"/>`;
        g += `<path d="${d}" fill="none" stroke="${s.col}" stroke-width="${s.w || 1.6}" stroke-linejoin="round"/>`
    });
    g += `<line x1="${ml}" x2="${W - mr}" y1="${mt + ph}" y2="${mt + ph}" stroke="var(--mute)"/>`;
    const placed = [], s0 = o.series[0];
    for (const L of o.labels.sort((a, b) => a.e - b.e)) {
        let py = 0;
        for (let i = 0; i < s0.xs.length; i++)if (Math.abs(s0.xs[i] - L.e) < .08 && s0.ys[i] > py) py = s0.ys[i];
        const w = tw(L.tx), x = X(L.e), tx = Math.max(ml + w / 2, Math.min(W - mr - w / 2, x)), y0 = Y(py) - 8;
        let y = y0, k = 0;
        while (placed.some(p => Math.abs(p.x - tx) < (p.w + w) / 2 && Math.abs(p.y - y) < 15) && k++ < 12) y -= 15;
        y = Math.max(y, 14);
        placed.push({ x: tx, y, w });
        if (y0 - y > 4) g += `<line x1="${x}" x2="${x}" y1="${y + 4}" y2="${Y(py) - 3}" stroke="var(--mute)"/>`;
        g += `<text x="${tx}" y="${y}" text-anchor="middle" class="pl">${esc(L.tx)}</text>`;
    }
    svg.innerHTML = g;
}

function drawCharts() {
    const ts = $('#tubeSvg');
    if (ts) {
        const c = snap(S), kv = c.t.kv, an = ANODE[c.t.anode], xs = [], ys = [];
        const s0 = an && kv > an.edge ? CINT(kv) * .12 * Math.min(1, ((kv - an.edge) / an.edge) ** 1.5 / 4) : 0;
        for (let E = .5; E <= kv; E += .05) {
            let v = tubeSpec(c, E);
            if (s0) for (const [, El, rel] of an.lines) {
                const d = (E - El) / .07;
                v += s0 * rel * filtT(c, El) * Math.exp(-d * d / 2) / (.07 * 2.5066)
            }
            xs.push(E);
            ys.push(v)
        }
        const mx = Math.max(...ys) || 1;
        drawSpec(ts, {
            series: [{
                xs,
                ys: ys.map(v => v / mx),
                col: 'var(--acc)',
                fill: 1
            }],
            xmax: kv,
            log: false,
            ylab: 'Relative intensity',
            labels: [],
            vl: exList(c.mat).map(e => ({ e: e.edge, tx: `${e.el} ${e.sh} edge` }))
        })
    }
}

function drawGeo() {
    window.dispatchEvent(new Event('xrf-geometry-change'));
    const svg = $('#geo');
    if (!svg) return;
    const W = svg.clientWidth, H = svg.clientHeight;
    if (!W || !H) return;
    const cx = W / 2, cy = H / 2, R = Math.min(W, H) / 2 - 30, st = S.ui.focus, t = S.t, d = S.d, s = S.s, m = matOf(S);
    GEO = { cx, cy, R };
    const ae = document.activeElement, fpk = ae && ae.closest && ae.closest('#geo .gp') ? ae.closest('#geo .gp').dataset.part : null;
    const gp = (k, c, r, lbl, inner) => `<g class="gp${DRAG && DRAG.moved && DRAG.k === k ? ' drag' : ''}" data-part="${k}" tabindex="0" role="button" aria-label="${lbl}"><title>${k === 'sample' ? 'Click to edit the sample' : 'Click to edit · drag to move · arrow keys nudge'}</title><circle class="ring" cx="${c[0]}" cy="${c[1]}" r="${r}"/>${inner}</g>`;
    const pol = (a, r) => [cx + Math.cos(rad(a)) * r, cy - Math.sin(rad(a)) * r], rr = v => R * Math.sqrt(Math.min(Math.max(+v || 0, 2), 200) / 200);
    const col = k => st === k ? 'var(--acc)' : 'var(--ink)';
    const mid = Math.atan2(Math.sin(rad(t.az)) + Math.sin(rad(d.az)), Math.cos(rad(t.az)) + Math.cos(rad(d.az))) * 180 / Math.PI + 180;
    let g = '';
    for (const v of [10, 50, 100, 200]) g += `<circle cx="${cx}" cy="${cy}" r="${rr(v)}" fill="none" stroke="var(--line)"${v < 200 ? ' stroke-dasharray="3 5"' : ''}/>`;
    for (let a = 0; a < 360; a += 10) {
        const L = a % 90 === 0 ? 10 : a % 30 === 0 ? 6 : 3, [x1, y1] = pol(a, R), [x2, y2] = pol(a, R - L);
        g += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="var(--mute)"/>`
    }
    const boxes = [], hit = b => boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]);
    const PT = pol(t.az, rr(t.dist)), PD = pol(d.az, rr(d.dist)), ang = P => Math.atan2(cy - P[1], cx - P[0]) * 180 / Math.PI, at = ang(PT), ad = ang(PD);
    const body = (P, a, len, hw) => {
        const [ox, oy] = pol(a, Math.hypot(P[0] - cx, P[1] - cy) + len);
        boxes.push([Math.min(P[0], ox) - hw, Math.min(P[1], oy) - hw, Math.max(P[0], ox) + hw, Math.max(P[1], oy) + hw])
    };
    body(PT, t.az, 50, 14);
    body(PD, d.az, 36, 15);
    const ticks = () => {
        let o = '';
        for (const a of [0, 90, 180, 270]) {
            const [x, y] = pol(a, R + 15), b = [x - 18, y - 9, x + 18, y + 9];
            if (hit(b)) continue;
            boxes.push(b);
            o += `<text x="${x}" y="${y}" class="tk" text-anchor="middle" dominant-baseline="middle">${a}°</text>`
        }
        for (const v of [50, 100]) {
            const [x, y] = pol(mid + 28, rr(v)), b = [x - 26, y - 9, x + 26, y + 9];
            if (hit(b)) continue;
            boxes.push(b);
            o += `<text x="${x}" y="${y}" class="tk" text-anchor="middle" dominant-baseline="middle">${v} mm</text>`
        }
        return o
    };
    const px = -Math.sin(rad(at)) * 8, py = Math.cos(rad(at)) * 8;
    g += `<polygon points="${PT[0]},${PT[1]} ${cx + px},${cy + py} ${cx - px},${cy - py}" fill="${col('tube')}" opacity=".16"/><line x1="${PT[0]}" y1="${PT[1]}" x2="${cx}" y2="${cy}" stroke="${col('tube')}" stroke-width="1.5"/><line x1="${cx}" y1="${cy}" x2="${PD[0]}" y2="${PD[1]}" stroke="${col('detector')}" stroke-width="1.5" stroke-dasharray="5 4"/>`;
    const sz = Math.min(34, 10 + Math.max(s.w, s.h) * 1.4), sr = Math.min(18, 5 + s.r * 1.4);
    g += gp('sample', [cx, cy], (rect() ? sz * .71 : sr) + 7, `Sample: ${esc(m.n)}, ${s.t} mm. Edit in sidebar`, rect() ? `<rect x="${cx - sz / 2}" y="${cy - sz / 2}" width="${sz}" height="${sz}" rx="2" fill="${col('sample')}"/>` : `<circle cx="${cx}" cy="${cy}" r="${sr}" fill="${col('sample')}"/>`);
    g += gp('tube', pol(t.az, Math.hypot(PT[0] - cx, PT[1] - cy) + 25), 31, `X-ray tube, ${t.dist} mm, ${t.az}°. Enter to edit, arrow keys to move`, `<g transform="translate(${PT[0]} ${PT[1]}) rotate(${at})"><rect x="-50" y="-13" width="42" height="26" rx="6" fill="${col('tube')}"/><rect x="-9" y="-6" width="9" height="12" rx="1.5" fill="${col('tube')}"/><rect x="-44" y="-13" width="5" height="26" fill="var(--panel)" opacity=".35"/></g>`);
    g += gp('detector', pol(d.az, Math.hypot(PD[0] - cx, PD[1] - cy) + 17), 26, `Detector, ${d.dist} mm, ${d.az}°. Enter to edit, arrow keys to move`, `<g transform="translate(${PD[0]} ${PD[1]}) rotate(${ad})">${d.housing ? `<rect x="-36" y="-14" width="38" height="28" rx="4" fill="none" stroke="${col('detector')}" stroke-width="1.5"/>` : ''}<rect x="-30" y="-9" width="28" height="18" rx="3" fill="${col('detector')}"/><rect x="-3" y="-7" width="3" height="14" fill="var(--panel)"/></g>`);
    const lab = (P, a, off, other, l1, l2, k) => {
        const r0 = Math.hypot(P[0] - cx, P[1] - cy) + off, [mx, my] = pol(a, r0), sx = Math.sin(rad(a)) * 30, sy = Math.cos(rad(a)) * 30, w = Math.max(tw(l1), tw(l2));
        const c1 = [mx + sx, my + sy], c2 = [mx - sx, my - sy], dd = q => Math.hypot(q[0] - other[0], q[1] - other[1]);
        const fit = ([x, y]) => {
            let an = x > mx + 5 ? 'start' : x < mx - 5 ? 'end' : 'middle';
            if (an === 'start' && x + w > W - 4) {
                an = 'end';
                x = Math.min(x, W - 4)
            }
            if (an === 'end' && x - w < 4) {
                an = 'start';
                x = Math.max(x, 4)
            }
            if (an === 'middle') x = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, x));
            y = Math.max(16, Math.min(H - 24, y));
            const x0 = an === 'start' ? x : an === 'end' ? x - w : x - w / 2;
            return {
                x,
                y,
                an,
                b: [x0, y - 14, x0 + w, y + 20]
            }
        };
        const cs = (dd(c1) >= dd(c2) ? [c1, c2] : [c2, c1]).map(fit), p = cs.find(c => !hit(c.b)) || cs[0];
        boxes.push(p.b);
        return `<g class="gl" data-part="${k}"><text x="${p.x}" y="${p.y - 2}" text-anchor="${p.an}" class="pl">${l1}</text><text x="${p.x}" y="${p.y + 15}" text-anchor="${p.an}" class="tk">${l2}</text></g>`
    };
    g += lab(PT, t.az, 26, PD, 'X-ray tube', `${t.dist} mm · ${t.az}°`, 'tube') + lab(PD, d.az, 18, PT, 'Detector', `${d.dist} mm · ${d.az}°`, 'detector') + ticks();
    const [sx, sy] = pol(mid, (rect() ? sz : sr * 2) / 2 + 22);
    g += `<g class="gl" data-part="sample"><text x="${sx}" y="${sy}" text-anchor="middle" dominant-baseline="middle" class="pl">${esc(m.n)} · ${s.t} mm</text></g>`;
    svg.innerHTML = g;
    if (fpk) {
        const n = svg.querySelector(`.gp[data-part="${fpk}"]`);
        if (n) n.focus({ preventScroll: true })
    }
}

function cfgJSON(c) {
    const m = c.mat, F0 = FILTERS[c.t.filter];
    return {
        _note: 'Illustrative structure generated by the prototype; field names must be aligned with the roboaixrf backend',
        world: {
            material: materialId(c.s.env),
            x_mm: c.s.wx,
            y_mm: c.s.wy,
            z_mm: c.s.wz
        },
        sample: {
            name: c.s.name,
            shape: c.s.shape === 'rect' ? 'Rectangular' : 'Circular',
            material: m.g ? materialId(m.g) : m.n,
            ...(m.g ? {} : { custom_material: { density_g_cm3: m.rho, composition: m.comp } }),
            ...(c.s.shape === 'rect' ? { width_mm: c.s.w, height_mm: c.s.h } : { radius_mm: c.s.r }),
            thickness_mm: c.s.t
        },
        tube: {
            name: c.t.name,
            spectrum_source: c.t.src === 'spekpy' ? 'SpekPy' : 'file',
            voltage_kV: c.t.kv,
            current_mA: c.t.ma,
            anode: c.t.anode,
            anode_angle_deg: c.t.angle,
            tube_type: c.t.type,
            focal_spot_mm: c.t.spot,
            focal_spot_to_sample_mm: c.t.dist,
            window_to_sample_mm: c.t.win,
            window_to_virtual_collimator_mm: c.t.coll,
            virtual_collimator_radius_mm: c.t.collR,
            elevation_deg: c.t.elev,
            azimuth_deg: c.t.az,
            window: { material: 'G4_Be', thickness_mm: c.t.be / 1000 },
            spekpy_filters: F0 ? [{ element: F0.m, thickness_mm: F0.t }] : [],
            geant4_filters: materialRows(c.t.g4f)
        },
        detector: {
            name: c.d.name,
            shape: c.d.shape === 'circ' ? 'Circular' : 'Rectangular',
            material: materialId(c.d.mat),
            radius_mm: c.d.r,
            thickness_mm: c.d.t,
            sample_to_detector_mm: c.d.dist,
            elevation_deg: c.d.elev,
            azimuth_deg: c.d.az,
            housing: {
                enabled: c.d.housing,
                aperture_radius_mm: c.d.ap,
                detector_clearance_mm: c.d.clr,
                housing_wall_mm: c.d.wall,
                cavity_wall_mm: c.d.cav,
                housing_material: materialId(c.d.hmat),
                cavity_wall_material: materialId(c.d.cmat),
                inner_cavity_medium: materialId(c.d.inner),
                window_material: materialId(c.d.wmat),
                window_thickness_mm: c.d.wt / 1000
            },
            components: materialRows(c.d.parts)
        },
        physics: {
            interaction_biasing: c.p.bias,
            secondary_splitting: c.p.split,
            fluorescence: c.p.fluo,
            auger: c.p.auger,
            pixe: c.p.pixe,
            ignore_cuts: c.p.ign,
            fluorescence_dataset: c.p.ds,
            max_energy_keV: c.p.emax,
            photoelectric_factor: c.p.fpe,
            compton_factor: c.p.fco,
            rayleigh_factor: c.p.fra,
            cuts: {
                electron: c.p.ce,
                gamma: c.p.cg,
                positron: c.p.cp,
                proton: c.p.cpr
            }
        },
        run: { name: c.r.name, beam_on_events: PRESETS[c.r.preset].ev, random_seed: c.r.seed }
    };
}
const IMAP = [
    ['world.material', 's.env'],
    ['world.x_mm', 's.wx'],
    ['world.y_mm', 's.wy'],
    ['world.z_mm', 's.wz'],
    ['sample.name', 's.name'],
    ['sample.thickness_mm', 's.t'],
    ['sample.width_mm', 's.w'],
    ['sample.height_mm', 's.h'],
    ['sample.radius_mm', 's.r'],
    ['tube.voltage_kV', 't.kv'],
    ['tube.current_mA', 't.ma'],
    ['tube.anode', 't.anode'],
    ['tube.anode_angle_deg', 't.angle'],
    ['tube.focal_spot_to_sample_mm', 't.dist'],
    ['tube.window_to_sample_mm', 't.win'],
    ['tube.azimuth_deg', 't.az'],
    ['tube.elevation_deg', 't.elev'],
    ['detector.material', 'd.mat'],
    ['detector.radius_mm', 'd.r'],
    ['detector.thickness_mm', 'd.t'],
    ['detector.sample_to_detector_mm', 'd.dist'],
    ['detector.azimuth_deg', 'd.az'],
    ['detector.elevation_deg', 'd.elev'],
    ['run.name', 'r.name'],
    ['run.random_seed', 'r.seed']
];

function save(quiet) {
    try {
        localStorage.setItem(KEY, JSON.stringify(S))
    } catch (e) { }
    if (!quiet) {
        const d = new Date();
        SAVED = `Saved automatically · ${pad(d.getHours())}:${pad(d.getMinutes())}`;
        const el = $('#saved');
        if (el) el.textContent = SAVED
    }
}

function toast(msg) {
    const t = $('#toast');
    t.textContent = msg;
    t.classList.add('on');
    clearTimeout(tt);
    tt = setTimeout(() => t.classList.remove('on'), 2600)
}

function copy(txt) {
    if (!navigator.clipboard) return toast('The browser blocked clipboard access');
    navigator.clipboard.writeText(txt).then(() => toast('Copied to clipboard'), () => toast('The browser blocked clipboard access'))
}

function keepFocus(fn) {
    const a = document.activeElement;
    let q = null;
    if (a && a !== document.body) {
        if (a.id) q = '#' + CSS.escape(a.id); else if (a.dataset.set) q = `[data-set="${a.dataset.set}"][data-v="${a.dataset.v}"]`; else if (a.dataset.grp) q = `[data-grp="${a.dataset.grp}"]`; else if (a.dataset.rsel) q = `[data-rsel="${a.dataset.rsel}"]`; else if (a.dataset.rtab) q = `[data-rtab="${a.dataset.rtab}"]`
    }
    fn();
    if (q) {
        const n = document.querySelector(q);
        if (n && n !== document.activeElement) n.focus({ preventScroll: true })
    }
}

function toSetup() {
    if (S.view === 'setup') return false;
    S.view = 'setup';
    if (location.hash !== '#setup') location.hash = 'setup';
    return true
}

function changed(re) {
    save();
    const sw = SIDE && toSetup();
    if (re) keepFocus(renderAll); else {
        if (sw) renderMain();
        updDerived();
        drawGeo();
        drawCharts()
    }
}

let jobSyncReady = false;
let runMessage = 'Connecting to backend...';
let stopWatching = null;


// Format the actual backend job status
function runLabel() {

    if (!RUN) {
        return runMessage;
    }

    const status = RUN.cancelRequested
        ? 'Cancellation requested'
        : RUN.status;

    return RUN.p === null
        ? status
        : `${status} · ${RUN.p}%`;
}


// Update the frontend using backend job information
function updateRun(job) {

    const progress = job.completed_percentage;

    RUN.job = job.slurm_job_id;
    RUN.databaseId = job.id;
    RUN.mergeId = job.merge_job_id;

    RUN.status =
        job.status ||
        job.simulation_status ||
        'Active';

    RUN.p = Number.isFinite(progress)
        ? Math.round(Math.max(0, Math.min(1, progress)) * 100)
        : null;

    tick();
}


// Update the progress display
function updProg(n) {
    n.innerHTML = RUN ? DV.prog() : '';
}


// Refresh the existing UI
function tick() {

    renderFoot();

    document
        .querySelectorAll('[data-d=prog],[data-d=pill]')
        .forEach(n => {

            if (n.dataset.d === 'prog') {
                updProg(n);
            } else {
                n.innerHTML = DV.pill();
            }

        });

    const r = $('[data-rs=run]');

    if (r) {
        r.textContent = RS.run();
    }
}


// Monitor the real Slurm job
function monitorSimulation() {

    stopWatching?.();

    const monitoredRun = RUN;

    if (!monitoredRun || !monitoredRun.job) {
        return;
    }

    stopWatching = watchJob('SIMULATION', {

        expectedJobId: monitoredRun.job,

        intervalMs: 4000,

        onUpdate(job) {

            if (RUN !== monitoredRun) return;

            updateRun(job);
        },

        onInactive({ result }) {

            if (RUN !== monitoredRun) return;

            const jobId = RUN.job;

            RUN = null;
            stopWatching = null;

            runMessage = 'Ready to submit simulation';
            tick();
            simulationInactive(jobId);
            if (S.view === 'results') renderMain();

            // Another active job may exist.
            if (result.active) {
                void restoreActiveSimulation();
            }
        },

        onError(error) {

            if (RUN !== monitoredRun) return;

            RUN.status = 'Monitoring unavailable';
            RUN.p = null;

            tick();

            console.error('Monitoring failed:', error);

            // Retry monitoring, not job submission.
            if (![401, 403].includes(error.status)) {

                setTimeout(() => {

                    if (RUN === monitoredRun) {
                        monitorSimulation();
                    }

                }, 4000);

            } else {
                toast('Session unavailable. Refresh the website.');
            }
        }
    });
}


// Restore an active simulation after page refresh
async function restoreActiveSimulation() {

    jobSyncReady = false;

    try {

        await initializeSession();

        const result = await getCurrentSimulation('SIMULATION');

        jobSyncReady = true;

        if (result.active && result.simulation) {

            const job = result.simulation;

            RUN = {
                job: job.slurm_job_id,
                name: `Simulation ${job.slurm_job_id}`,
                ev: job.beam_on,
                status: 'Active',
                p: null,
                cancelRequested: false
            };

            updateRun(job);

            monitorSimulation();

        } else {

            RUN = null;
            runMessage = 'Ready to submit simulation';
        }

    } catch (error) {

        runMessage =
            `Backend connection failed: ${error.message}`;

        console.error(error);
    }

    tick();

    if (S.view === 'results') {
        renderMain();
    }
}


// Submit an actual simulation
async function runStart() {

    if (
        !jobSyncReady ||
        RUN ||
        checks().some(c => c.lv === 'err')
    ) {
        return;
    }

    let config;

    try {

        config = getBackendConfig();

    } catch (error) {

        toast(error.message);

        console.error('Configuration error:', error);

        return;
    }


    const name = (S.r.name || '').trim() || 'run';

    const preset = PRESETS[S.r.preset];

    RUN = {
        job: null,
        name,
        ev: preset.ev,
        status: 'Submitting',
        p: null,
        cancelRequested: false
    };

    setNav(false);

    if (S.view !== 'results') {
        location.hash = 'results';
    } else {
        renderMain();
    }

    tick();


    try {

        await initializeSession();

        const response = await runSimulation({

            simulation_name: name,

            config,

            beam_on: preset.ev,

            cluster_node: 1,

            number_of_threads: 10,

            cluster_chunks_per_node: 1,

            random_seed: S.r.seed
        });


        RUN.job = response.job_id;
        RUN.mergeId = response.merge_id;

        RUN.status = 'Submitted';

        tick();

        toast(`Simulation submitted: ${RUN.job}`);

        // Allow time for backend job registration.
        const submittedRun = RUN;

        setTimeout(() => {

            if (RUN === submittedRun) {
                monitorSimulation();
            }

        }, 4000);


    } catch (error) {

        console.error('Simulation submission failed:', error);

        RUN = null;

        runMessage = error.message;

        // A server or network error may happen after
        // the cluster has already accepted the job.
        if (!error.status || error.status >= 500) {

            jobSyncReady = false;

            runMessage =
                'Submission outcome unknown. ' +
                'Check backend and Slurm before retrying.';
        }

        tick();

        if (S.view === 'results') {
            renderMain();
        }

        toast(runMessage);

        if (error.status === 403) refreshQuota();
        if (error.status === 409) {
            void restoreActiveSimulation();
        }
    }
}


// Cancel an actual simulation
async function runCancel() {

    if (
        !RUN ||
        !RUN.job ||
        RUN.canceling ||
        RUN.cancelRequested
    ) {
        return;
    }

    const job = RUN;

    job.canceling = true;

    tick();

    try {

        await stopSimulation(job.job);

        if (RUN !== job) return;

        job.cancelRequested = true;

        toast(`Cancellation requested for job ${job.job}`);

        // Continue monitoring until the job becomes inactive.

    } catch (error) {

        console.error('Cancellation failed:', error);

        toast(error.message);

    } finally {

        job.canceling = false;

        tick();
    }
}

function onInput(e) {
    const el = e.target, d = el.dataset;
    SIDE = !!el.closest('#side');
    if ('matsel' in d) {
        if (el.value) {
            S.s.mat = el.value;
            S.s.g4 = '';
            S.ui.matEdit = false
        }
        return changed(true)
    }
    if (d.k) {
        let v;
        if (el.type === 'checkbox') v = el.checked;
        else if (el.type === 'number' || el.type === 'range') {
            v = parseFloat(el.value);
            const bad = !Number.isFinite(v);
            el.closest('.inp')?.classList.toggle('bad', bad);
            if (bad) return
        }
        else v = el.value;
        if (d.k === 't.elev' || d.k === 'd.elev') {
            v = clamp(v, 0, 180);
            el.value = v;
        }
        if (d.k === 't.dist') {
            if (!TBASE) TBASE = tSnap();
            tubeDist(v, TBASE)
        } else set(d.k, v);
        if (el.type === 'range' || el.type === 'number') document.querySelectorAll(`[data-k="${d.k}"]`).forEach(o => {
            if (o !== el) o.value = v;
            if (o.type === 'range') o.style.setProperty('--p', (v - o.min) / (o.max - o.min) * 100 + '%')
        });
        return changed(el.type === 'checkbox');
    }
    if (d.li) {
        const [g, k] = d.li.split('.'), row = S[g][k][+d.i];
        row[d.c] = d.c === 'm' && MATERIAL_LISTS.has(d.li) ? materialId(el.value) : el.type === 'number' ? parseFloat(el.value) : el.value;
        return changed(false)
    }
    if (d.dr) {
        S.ui.draft[d.dr] = el.type === 'number' ? parseFloat(el.value) : el.value;
        return
    }
    if (d.dc !== undefined) {
        S.ui.draft.comp[+d.dc][+d.c] = d.c === '1' ? parseFloat(el.value) : el.value.trim();
        $('#drSum').innerHTML = sumTxt();
        return
    }
}

function onClick(e) {
    const b = e.target.closest('button');
    if (!b) return;
    const d = b.dataset;
    SIDE = !!b.closest('#side');
    if (d.grp) {
        const g = d.grp, open = b.getAttribute('aria-expanded') !== 'true';
        S.ui.grp[g] = open;
        b.setAttribute('aria-expanded', String(open));
        $('#gb-' + g).hidden = !open;
        return save(true)
    }
    if (d.goto) return goto(d.goto, true);
    if (d.ex) {
        const x = EX[+d.ex];
        for (const [k, v] of Object.entries(x.v)) set(k, v);
        S.ui.matEdit = false;
        toSetup();
        changed(true);
        return toast(`Loaded example “${x.n}”. Check the parameters, then click Run`)
    }
    if ('exp' in d) return copy(JSON.stringify(cfgJSON(snap(S)), null, 2));
    if (d.themeSet) {
        S.ui.theme = d.themeSet;
        applyTheme(true);
        return save(true)
    }
    if (d.set) {
        set(d.set, d.v);
        return changed(true)
    }
    if ('q' in d) {
        const f = b.closest('.f');
        f.classList.toggle('open');
        return b.setAttribute('aria-expanded', String(f.classList.contains('open')))
    }
    if ('medit' in d) {
        S.ui.matEdit = true;
        S.ui.draft = { name: '', rho: 8, comp: [['Fe', .5], ['Cu', .5]] };
        renderSide();
        return $('#dr-n')?.focus()
    }
    if ('dradd' in d) {
        S.ui.draft.comp.push(['', 0]);
        return renderSide()
    }
    if (d.drdel) {
        S.ui.draft.comp.splice(+d.drdel, 1);
        return renderSide()
    }
    if ('drnorm' in d) {
        const c = S.ui.draft.comp, s = c.reduce((a, r) => a + (+r[1] || 0), 0);
        if (s > 0) c.forEach(r => r[1] = +((+r[1] || 0) / s).toFixed(4));
        return renderSide()
    }
    if ('drcancel' in d) {
        S.ui.matEdit = false;
        return renderSide()
    }
    if ('drsave' in d) {
        const dr = S.ui.draft, s = dr.comp.reduce((a, r) => a + (+r[1] || 0), 0);
        if (!dr.name.trim()) return toast('Enter a material name');
        if (!(dr.rho > 0)) return toast('Density must be greater than 0');
        if (dr.comp.some(r => !/^[A-Z][a-z]?$/.test(r[0]))) return toast('Invalid element symbol; use e.g. Fe, Cu');
        if (Math.abs(s - 1) > 1e-3) return toast('Mass fractions must add up to 1');
        const id = 'c' + Date.now(), comp = {};
        dr.comp.forEach(r => comp[r[0]] = (comp[r[0]] || 0) + +r[1]);
        S.mats[id] = { n: dr.name.trim(), rho: dr.rho, comp };
        S.s.mat = id;
        S.s.g4 = '';
        S.ui.matEdit = false;
        toast('Saved material: ' + dr.name.trim());
        return changed(true)
    }
    if (d.mdel) {
        delete S.mats[d.mdel];
        S.s.mat = 'Fe';
        return changed(true)
    }
    if (d.add) {
        const [g, k] = d.add.split('.');
        S[g][k].push(clone(LISTDEF[d.add]));
        return changed(true)
    }
    if (d.del) {
        const [g, k] = d.del.split('.');
        S[g][k].splice(+d.i, 1);
        return changed(true)
    }
    if ('cancel' in d) return runCancel();
    if ('vis' in d) return toast('Geant4 visualization requires backend integration.');
    if ('rec' in d) {
        S.p = clone(DEF.p);
        toast('Recommended physics restored');
        return changed(true)
    }
    if ('svsave' in d) {
        const nm = $('#svName').value.trim() || 'Set ' + (S.saved.length + 1);
        S.saved.push({ name: nm, x: clone(S.x) });
        toast('Saved: ' + nm);
        return changed(true)
    }
    if (d.svload) {
        S.x = clone(S.saved[+d.svload].x);
        toast('Loaded: ' + S.saved[+d.svload].name);
        return changed(true)
    }
}

function parseSpec(t, config) {
    const xs = [], ys = [];
    let one = 0;
    for (const line of t.split(/\r?\n/)) {
        if (!line.trim()) continue;
        const p = line.trim().split(/[\s,;]+/).map(Number).filter(Number.isFinite);
        if (!p.length) continue;
        if (p.length >= 2) {
            xs.push(p[0]);
            ys.push(p[1])
        } else {
            one++;
            xs.push(NaN);
            ys.push(p[0])
        }
    }
    if (one > xs.length / 2) {
        const zero = config?.detector_zero_offset ?? S.x.zero;
        const gain = config?.detector_gain_kev ?? S.x.gain;
        for (let i = 0; i < xs.length; i++) xs[i] = zero + (i + .5) * gain;
    }
    else {
        for (let i = xs.length - 1; i >= 0; i--)if (!Number.isFinite(xs[i])) {
            xs.splice(i, 1);
            ys.splice(i, 1)
        }
        if (xs.length && Math.max(...xs) > 200) for (let i = 0; i < xs.length; i++)xs[i] /= 1000
    }
    return { xs, ys };
}

function importCfg(f) {
    f.text().then(t => {
        let o;
        try {
            o = JSON.parse(t)
        } catch (err) {
            return toast('Not valid JSON: ' + f.name)
        }
        let n = 0;
        for (const [p, k] of IMAP) {
            const v = p.split('.').reduce((a, q) => a && a[q], o);
            if (v !== undefined && typeof v === typeof getDef(k)) {
                set(k, v);
                n++
            }
        }
        const sample = o?.sample;
        if (typeof sample?.material === 'string' && !sample.custom_material) {
            const id = materialId(sample.material);
            const hit = Object.entries(PM).find(([, mm]) => mm.g === id);
            if (hit) {
                S.s.mat = hit[0];
                S.s.g4 = '';
                n++;
            } else if (id.startsWith('G4_')) {
                S.s.g4 = id;
                n++;
            }
        }
        for (const [path, key] of [
            ['housing_material', 'hmat'],
            ['cavity_wall_material', 'cmat'],
            ['inner_cavity_medium', 'inner'],
            ['window_material', 'wmat']
        ]) {
            const value = o?.detector?.housing?.[path];
            if (typeof value === 'string') {
                set('d.' + key, value);
                n++;
            }
        }
        // Existing prototype-format accessory arrays only; backend schema is not yet verified.
        for (const [rows, key] of [[o?.tube?.geant4_filters, 't.g4f'], [o?.detector?.components, 'd.parts']]) {
            if (Array.isArray(rows) && rows.every(r => r && typeof r.m === 'string' && Number.isFinite(r.th) && (key === 't.g4f' || (['coll', 'mask', 'filt'].includes(r.kind) && ['circ', 'rect'].includes(r.shape) && Number.isFinite(r.a))))) {
                set(key, materialRows(rows));
                n++;
            }
        }
        if (!n) return toast('No importable fields found: ' + f.name);
        toSetup();
        changed(true);
        toast(`Imported ${n} parameters from ${f.name}`)
    });
}

function onChange(e) {
    const el = e.target, f = el.files && el.files[0];
    SIDE = !!el.closest('#side');
    if (MATERIAL_FIELDS.has(el.dataset.k) && el.type === 'text') {
        el.value = materialLabel(get(el.dataset.k));
        return;
    }
    if (MATERIAL_LISTS.has(el.dataset.li) && el.dataset.c === 'm') {
        el.value = materialLabel(get(el.dataset.li)[+el.dataset.i].m);
        return;
    }
    if (el.dataset.file) {
        set(el.dataset.file, f ? f.name : '');
        return changed(true)
    }
    if (el.id === 'impFile') {
        el.value = '';
        if (f) importCfg(f)
    }
}
let DRAG = null, GEO = null;
const geoPolar = e => {
    const r = $('#geo').getBoundingClientRect(), x = e.clientX - r.left - GEO.cx, y = e.clientY - r.top - GEO.cy;
    return { a: Math.atan2(-y, x) * 180 / Math.PI, r: Math.hypot(x, y) }
};
const rrOf = v => GEO.R * Math.sqrt(Math.min(Math.max(+v || 0, 2), 200) / 200);
const wrap180 = a => ((a + 180) % 360 + 360) % 360 - 180;

function openGroup(k, user) {
    for (const g of Object.keys(S.ui.grp)) S.ui.grp[g] = g === k;
    goto(k, user)
}
let TBASE = null;
const tSnap = () => ({ dist: +S.t.dist, win: +S.t.win, coll: +S.t.coll });

function tubeDist(v, b) {
    S.t.dist = v;
    const off = b.dist - b.win;
    if (!(off > 0 && b.win > 0)) return;
    const w = v - off;
    if (w >= 1) {
        S.t.win = +w.toPrecision(4);
        S.t.coll = +(b.coll * w / b.win).toPrecision(4)
    } else {
        S.t.win = b.win;
        S.t.coll = b.coll
    }
    for (const k of ['t.win', 't.coll']) document.querySelectorAll(`[data-k="${k}"]`).forEach(o => {
        if (o !== document.activeElement) {
            o.value = get(k);
            o.closest('.inp')?.classList.remove('bad')
        }
    })
}

function readGeometry() {
    return {
        sample: { ...S.s },
        sampleName: matOf(S).n,
        tube: { ...S.t },
        detector: { ...S.d },
        minTube: minDist('t')
    };
}

function chooseGeometry(kind) {
    SIDE = false;
    openGroup(kind, false);
}

function updateGeometry(kind, a) {
    const g = kind === 'tube' ? 't' : 'd';
    if (![a.dist, a.az, a.elev].every(Number.isFinite)) return;
    const dist = Math.max(minDist(g), Math.round(a.dist * 10) / 10);
    S[g].az = ((Math.round(a.az * 10) / 10) % 360 + 360) % 360;
    S[g].elev = clamp(Math.round(a.elev * 10) / 10, 0, 180);
    if (g === 't') tubeDist(dist, tSnap()); else S[g].dist = dist;
    for (const field of ['dist', 'az', 'elev']) document.querySelectorAll(`[data-k="${g}.${field}"]`).forEach(el => {
        el.value = S[g][field];
        el.closest('.inp')?.classList.remove('bad');
    });
    SIDE = false;
    changed(false);
}

function minDist(g) {
    if (g !== 't') return 5;
    const off = +S.t.dist - (+S.t.win);
    return off > 0 ? Math.ceil(off) + 1 : 2
}

function setGeo(g, a, v, live) {
    S[g].az = a;
    if (g === 't') tubeDist(v, (DRAG && DRAG.base) || tSnap()); else S[g].dist = v;
    for (const [k, val] of [[g + '.az', a], [g + '.dist', v]]) document.querySelectorAll(`[data-k="${k}"]`).forEach(o => {
        o.value = val;
        o.closest('.inp')?.classList.remove('bad');
        if (o.type === 'range') o.style.setProperty('--p', (val - o.min) / (o.max - o.min) * 100 + '%')
    });
    if (live) {
        updDerived();
        drawGeo()
    } else {
        SIDE = false;
        changed(false)
    }
}

function geoDown(e) {
    const p = e.target.closest && e.target.closest('#geo [data-part]');
    if (!p || e.button > 0 || !GEO) return;
    const k = p.dataset.part;
    DRAG = {
        k,
        id: e.pointerId,
        x0: e.clientX,
        y0: e.clientY,
        moved: false
    };
    if (k !== 'sample' && p.classList.contains('gp')) {
        const o = S[k === 'tube' ? 't' : 'd'], c = geoPolar(e);
        DRAG.da = wrap180(c.a - (+o.az || 0));
        DRAG.dr = c.r - rrOf(o.dist);
        if (k === 'tube') DRAG.base = tSnap()
    } else DRAG.click = true;
    e.preventDefault()
}

function geoMove(e) {
    if (!DRAG || e.pointerId !== DRAG.id || DRAG.click) return;
    if (!DRAG.moved) {
        if (Math.hypot(e.clientX - DRAG.x0, e.clientY - DRAG.y0) < 4) return;
        DRAG.moved = true;
        document.body.classList.add('dragging');
        openGroup(DRAG.k, false)
    }
    const g = DRAG.k === 'tube' ? 't' : 'd', c = geoPolar(e), a = ((Math.round(c.a - DRAG.da) % 360) + 360) % 360, r = Math.max(0, c.r - DRAG.dr);
    const v = Math.max(minDist(g), Math.min(200, Math.round(200 * (r / GEO.R) ** 2)));
    if (a !== +S[g].az || v !== +S[g].dist) setGeo(g, a, v, true)
}

function geoUp(e) {
    if (!DRAG || e.pointerId !== DRAG.id) return;
    const d = DRAG;
    DRAG = null;
    document.body.classList.remove('dragging');
    if (d.moved) {
        save();
        drawGeo()
    } else if (e.type === 'pointerup') openGroup(d.k, true)
}

function geoKey(e) {
    const p = e.target.closest && e.target.closest('#geo .gp');
    if (!p) return;
    const k = p.dataset.part;
    if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        return openGroup(k, true)
    }
    if (k === 'sample') return;
    const g = k === 'tube' ? 't' : 'd', st = e.shiftKey ? 5 : 1;
    let a = +S[g].az || 0, v = +S[g].dist || 0;
    if (e.key === 'ArrowLeft') a += st; else if (e.key === 'ArrowRight') a -= st; else if (e.key === 'ArrowUp') v += st; else if (e.key === 'ArrowDown') v -= st; else return;
    e.preventDefault();
    if (S.ui.focus !== k) {
        S.ui.focus = k;
        document.querySelectorAll('.grp').forEach(n => n.classList.toggle('on', n.dataset.g === k))
    }
    setGeo(g, ((a % 360) + 360) % 360, Math.max(minDist(g), v), false)
}

function goto(g, user) {
    S.ui.grp[g] = true;
    S.ui.focus = g;
    save(true);
    if (user && toSetup()) renderMain();
    renderSide();
    drawGeo();
    if (user && MQ.matches) setNav(true);
    const el = $(`.grp[data-g="${g}"]`), sb = $('#side');
    if (!el) return;
    sb.scrollTo({ top: el.offsetTop - 2, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
    if (user) el.querySelector('.gh').focus({ preventScroll: true });
}

function show() {
    const h = location.hash.slice(1), grp = GROUPS.some(g => g.id === h), v = h === 'results' || h === 'setup' ? h : grp ? 'setup' : 'home', moved = S.view !== v;
    S.view = v;
    renderMain();
    if (moved) window.scrollTo(0, 0);
    if (v === 'home') setNav(false);
    if (grp) goto(h, false);
}
const MQ = matchMedia('(max-width:899px)');

function setNav(open) {
    document.body.classList.toggle('nav-open', open && MQ.matches);
    $('#sbOpen').setAttribute('aria-expanded', String(open && MQ.matches));
    $('#sb').inert = MQ.matches && !open
}

function sbMode() {
    if (!MQ.matches) setNav(false); else $('#sb').inert = !document.body.classList.contains('nav-open')
}

function applyTheme(user) {
    const t = S.ui.theme || 'system', r = document.documentElement;
    if (t === 'light' || t === 'dark') r.dataset.theme = t; else if (user) delete r.dataset.theme;
    document.querySelectorAll('[data-theme-set]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.themeSet === t)));
}

function bind() {
    document.addEventListener('input', onInput);
    document.addEventListener('pointerdown', geoDown);
    window.addEventListener('pointermove', geoMove);
    window.addEventListener('pointerup', geoUp);
    window.addEventListener('pointercancel', geoUp);
    document.addEventListener('keydown', geoKey);
    document.addEventListener('focusin', e => {
        if (e.target.dataset && e.target.dataset.k === 't.dist') TBASE = tSnap()
    });
    document.addEventListener('focusout', e => {
        if (e.target.dataset && e.target.dataset.k === 't.dist') TBASE = null
    });
    document.addEventListener('click', onClick);
    document.addEventListener('change', onChange);
    document.addEventListener('toggle', e => {
        const a = e.target.dataset && e.target.dataset.adv;
        if (a) {
            S.ui.open[a] = e.target.open;
            save(true)
        }
    }, true);
    addEventListener('hashchange', show);
    const hb = $('#helpBtn'), setHelp = () => {
        document.body.classList.toggle('help', S.ui.help);
        hb.setAttribute('aria-pressed', String(S.ui.help));
        const l = S.ui.help ? 'Hide all hints' : 'Show all hints';
        hb.title = l;
        hb.setAttribute('aria-label', l)
    };
    setHelp();
    hb.onclick = () => {
        S.ui.help = !S.ui.help;
        setHelp();
        save(true)
    };
    const side = $('#side'), fx = e => {
        const t = e.target, g = t.closest && t.closest('.grp'), id = g ? g.dataset.g : null;
        if (S.view === 'home' && t.closest && t.closest('.gb') && toSetup()) renderMain();
        if (id && id !== S.ui.focus) {
            S.ui.focus = id;
            document.querySelectorAll('.grp').forEach(n => n.classList.toggle('on', n.dataset.g === id));
            drawGeo()
        }
    };
    side.addEventListener('focusin', fx);
    side.addEventListener('pointerdown', fx);
    const ask = $('#rstAsk'), rb = $('#rstBtn'), closeAsk = () => {
        ask.hidden = true;
        rb.setAttribute('aria-expanded', 'false')
    };
    rb.onclick = () => {
        ask.hidden = !ask.hidden;
        rb.setAttribute('aria-expanded', String(!ask.hidden));
        if (!ask.hidden) $('#rstYes').focus()
    };
    $('#rstNo').onclick = () => {
        closeAsk();
        rb.focus()
    };
    $('#rstYes').onclick = () => {
        const keep = {
            mats: S.mats,
            saved: S.saved,
            ui: S.ui,
            view: S.view
        };
        S = Object.assign(fresh(), keep);
        S.ui.matEdit = false;
        closeAsk();
        save();
        renderAll();
        rb.focus();
        toast('Parameters reset to defaults')
    };
    $('#runBtn').onclick = runStart;
    $('#runBtn2').onclick = runStart;
    const ob = $('#sbOpen');
    ob.onclick = () => {
        setNav(true);
        $('#sbClose').focus()
    };
    $('#sbClose').onclick = () => {
        setNav(false);
        ob.focus()
    };
    $('#scrim').onclick = () => {
        setNav(false);
        ob.focus()
    };
    document.addEventListener('keydown', e => {
        if (e.key !== 'Escape') return;
        if (document.body.classList.contains('nav-open')) {
            setNav(false);
            ob.focus()
        } else if (!ask.hidden) {
            closeAsk();
            rb.focus()
        }
    });
    MQ.addEventListener('change', sbMode);
    new ResizeObserver(() => {
        drawGeo();
        drawCharts()
    }).observe($('#main'));
}

export function startPrototype(data) {
    let d = data && data.s ? data : null;
    if (!d) {
        try {
            d = JSON.parse(localStorage.getItem(KEY) || 'null')
        } catch (e) {
            d = null
        }
    }
    S = fresh();
    if (d && d.s) {
        for (const g of ['s', 't', 'd', 'r', 'p', 'x']) Object.assign(S[g], d[g] || {});
        for (const k of ['mats', 'saved']) if (d[k] !== undefined) S[k] = d[k];
        const ui = d.ui || {};
        Object.assign(S.ui, ui, { grp: { ...S.ui.grp }, open: { ...(ui.open || {}) } });
        S.ui.matEdit = false;
        S.ui.focus = null
    }
    normalizeMaterialState(S);
    document.querySelectorAll('[data-ic]').forEach(n => {
        n.innerHTML = ic(n.dataset.ic, +n.dataset.s || 16)
    });
    bind();
    applyTheme(false);
    renderSide();
    renderFoot();
    show();
    sbMode();
    if (import.meta.env.DEV) {
    window.getBackendConfig = getBackendConfig;
}

void restoreActiveSimulation();

}
export function getBackendConfig() {

    const config = snap(S);

    const filter = FILTERS[config.t.filter];

    return buildSimulationConfig(config, filter);
}