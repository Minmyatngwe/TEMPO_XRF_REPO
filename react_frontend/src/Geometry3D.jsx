import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls, TransformControls, Line, GizmoHelper, GizmoViewport } from '@react-three/drei';
import { Vector3, Quaternion } from 'three';
import { positionOf, anglesOf, clamp, separation } from './geometryMath.js';
import FullscreenPanel from './FullscreenPanel.jsx';

// -----------------------------------------------------------------------------
// 01. Shared constants and numeric helpers
// -----------------------------------------------------------------------------
const O = [0, 0, 0];
const palette = { tube: '#38b6cf', detector: '#a49af5', sample: '#d8a85a' };
const pos = (v, f = 1) => Number.isFinite(+v) && +v > 0 ? +v : f;
const fmt = v => Number.isFinite(+v) ? Number((+v).toFixed(1)) : 0;
const names = { tube: 'X-ray tube', detector: 'Detector', sample: 'Sample' };
const fitRadius = m => Math.max(20, pos(m.tube.dist), pos(m.detector.dist), pos(m.sample.w) / 2, pos(m.sample.h) / 2, pos(m.sample.r));
const referenceStep = r => {
    const n = r / 3, p = 10 ** Math.floor(Math.log10(n)), v = n / p;
    return p * (v >= 5 ? 5 : v >= 2 ? 2 : 1);
};

// -----------------------------------------------------------------------------
// 02. Basic 3D geometry components
// -----------------------------------------------------------------------------

function Cylinder({ r1, r2 = r1, h, y, color, metal = 0.15 }) {

    return <mesh position={[0, y, 0]}>
        <cylinderGeometry args={[r1, r2, h, 48]} />
        <meshStandardMaterial color={color} metalness={metal} roughness={0.57} />
    </mesh>;
}
// Accessory colors indicate component type, not material composition.
const accessory = { filter: '#e8b65f', window: '#7bd5e6', coll: '#8298bb', mask: '#d49ae9', housing: '#708198', virtual: '#49c9ad' };
const nonneg = v => Number.isFinite(+v) ? Math.max(0, +v) : 0;
const materialName = v => String(v || '').replace(/^G4_/, '');

function Annulus({ outer, inner, h, y, color, opacity = 1, cut = false }) {

    const a = Math.max(.001, Math.min(inner, outer * .96)), sweep = cut ? Math.PI * 1.48 : Math.PI * 2, begin = cut ? Math.PI * .26 : 0;

    const mat = { color, metalness: .18, roughness: .65, transparent: opacity < 1, opacity, depthWrite: opacity === 1, side: 2 };

    return <group position={[0, y, 0]}>

        <mesh>
            <cylinderGeometry args={[outer, outer, h, 48, 1, true, begin, sweep]} />
            <meshStandardMaterial {...mat} />
        </mesh>

        <mesh>
            <cylinderGeometry args={[a, a, h, 48, 1, true, begin, sweep]} />
            <meshStandardMaterial {...mat} />
        </mesh>

        {[-1, 1].map(k => <mesh key={k} position={[0, k * h / 2, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[a, outer, 48, 1, begin - Math.PI / 2, sweep]} />
            <meshStandardMaterial {...mat} />
        </mesh>)}

    </group>;
}

function SquareAperture({ outer, inner, h, y, color, cut = false }) {

    const a = Math.max(.001, Math.min(inner, outer * .96)), w = outer - a;

    return <group position={[0, y, 0]}>
        {[

            [[0, 0, -(outer + a) / 2], [2 * outer, h, w]],

            [[-(outer + a) / 2, 0, 0], [w, h, 2 * a]],

            [[(outer + a) / 2, 0, 0], [w, h, 2 * a]],

            [[0, 0, (outer + a) / 2], [2 * outer, h, w]]

        ].slice(0, cut ? 3 : 4).map(([p, dim], i) => <mesh key={i} position={p}>
            <boxGeometry args={dim} />
            <meshStandardMaterial color={color} roughness={.65} />
        </mesh>)}
    </group>;
}

function Plate({ radius, h, y, color, rect = false, opacity = 1 }) {

    return <mesh position={[0, y, 0]}>
        {rect ? <boxGeometry args={[2 * radius, h, 2 * radius]} /> : <cylinderGeometry args={[radius, radius, h, 48]} />}
        <meshStandardMaterial
            color={color}
            roughness={.65}
            transparent={opacity < 1}
            opacity={opacity}
            depthWrite={opacity === 1}
        />
    </mesh>;
}

// -----------------------------------------------------------------------------
// 03. X-ray tube accessories
// -----------------------------------------------------------------------------

function TubeAccessories({ cfg, unit }) {
    // Tube origin is focal spot. Window and virtual collimator use configured distances.

    const windowY = -(nonneg(cfg.dist) - nonneg(cfg.win)), collY = windowY - nonneg(cfg.coll);

    const rad = unit * .45, minH = unit * .055;

    let offset = minH;

    const filters = (cfg.g4f || []).filter(f => nonneg(f.th) > 0).map((f, i) => {

        const h = Math.max(minH, Math.min(unit * .30, nonneg(f.th))), y = windowY - offset - h / 2;

        offset += h + minH * .55;

        return <Plate key={i} radius={rad} h={h} y={y} color={accessory.filter} />;

    });

    const vr = Math.max(unit * .12, Math.min(unit * .7, nonneg(cfg.collR)));

    const points = Array.from({ length: 65 }, (_, i) => {
        const a = i * Math.PI / 32;
        return [vr * Math.cos(a), collY, vr * Math.sin(a)];
    });

    return <>

        {nonneg(cfg.be) > 0 && <Plate
            radius={rad}
            h={Math.max(minH, Math.min(unit * .12, nonneg(cfg.be) / 1000))}
            y={windowY}
            color={accessory.window}
            opacity={.75}
        />}

        {filters}

        {nonneg(cfg.collR) > 0 && <Line
            points={points}
            color={accessory.virtual}
            dashed
            dashSize={unit * .065}
            gapSize={unit * .045}
            lineWidth={2}
            depthWrite={false}
        />}

    </>;
}

// -----------------------------------------------------------------------------
// 04. Detector assembly and housing
// -----------------------------------------------------------------------------

function DetectorAssembly({ cfg, unit, cut, show }) {

    const rect = cfg.shape === 'rect', Aperture = rect ? SquareAperture : Annulus;
    // Active face is the configured reference point. Remaining axial offsets are schematic.
    // Preserve relative sizes where possible, magnify very thin parts for readability.

    const activeR = unit * .40, factor = activeR / pos(cfg.r, 4), activeH = Math.max(unit * .10, Math.min(unit * .55, nonneg(cfg.t) * factor));

    const apertureR = Math.max(unit * .10, Math.min(unit * .80, nonneg(cfg.ap) * factor));

    const innerR = Math.max(activeR, apertureR) + Math.max(unit * .08, Math.min(unit * .25, nonneg(cfg.clr) * factor * .35));

    const linerH = Math.max(unit * .04, Math.min(unit * .20, nonneg(cfg.cav) * factor));

    const wallH = Math.max(unit * .05, Math.min(unit * .25, nonneg(cfg.wall) * factor));

    const front = -Math.max(unit * .26, Math.min(unit * .65, nonneg(cfg.clr) * factor));

    const back = activeH + unit * .34, length = back - front, center = (front + back) / 2;

    const outerR = innerR + linerH + wallH;

    const faceH = unit * .075;

    const external = (cfg.parts || []).filter(p => p.kind !== 'mask' && nonneg(p.th) > 0);

    const masks = (cfg.parts || []).filter(p => p.kind === 'mask' && nonneg(p.th) > 0);

    let offset = cfg.housing ? -front + faceH + unit * .07 : unit * .06;

    const renderPart = (p, i, y, h) => {

        const square = p.shape === 'rect', PartAperture = square ? SquareAperture : Annulus;

        const a = nonneg(p.a) * factor * (square ? .5 : 1), r = Math.max(unit * .48, Math.min(unit * .85, Math.max(a + unit * .12, activeR + unit * .10)));

        if (p.kind === 'filt')
            return <Plate
                key={i}
                radius={Math.max(unit * .14, Math.min(unit * .85, a || r))}
                h={h}
                y={y}
                rect={square}
                color={accessory.filter}
            />;

        return <PartAperture
            key={i}
            outer={r}
            inner={Math.max(unit * .045, a)}
            h={h}
            y={y}
            color={p.kind === 'mask' ? accessory.mask : accessory.coll}
        />;

    };

    return <>

        <Plate radius={activeR} h={activeH} y={activeH / 2} rect={rect} color="#a49af5" />

        <Plate radius={activeR * .92} h={unit * .045} y={-unit * .023} rect={rect} color="#c5d5ef" />

        <Plate radius={activeR * .75} h={unit * .19} y={back + unit * .10} rect={rect} color="#8795ac" />

        {show && cfg.housing && <>

            <Aperture
                outer={outerR}
                inner={innerR + linerH}
                h={length}
                y={center}
                color={accessory.housing}
                cut={cut}
            />

            {nonneg(cfg.cav) > 0 && <Aperture
                outer={innerR + linerH - unit * .006}
                inner={innerR}
                h={length - unit * .03}
                y={center}
                color="#a2aab7"
                cut={cut}
            />}

            <Aperture
                outer={outerR}
                inner={apertureR}
                h={faceH}
                y={front - faceH / 2}
                color={accessory.housing}
                cut={cut}
            />

            {nonneg(cfg.wt) > 0 && <Plate
                radius={apertureR * .98}
                h={unit * .035}
                y={front - faceH - unit * .035}
                rect={rect}
                color={accessory.window}
                opacity={.55}
            />}

            {masks.map((p, i) => {
                const pitch = (-front) / (masks.length + 1), h = Math.min(pitch * .65, Math.max(unit * .03, nonneg(p.th) * factor));
                return renderPart(p, 'm' + i, front + pitch * (i + 1), h);
            })}

        </>}

        {show && external.map((p, i) => {
            const h = Math.max(unit * .065, Math.min(unit * .32, nonneg(p.th) * factor)), y = -offset - h / 2;
            offset += h + unit * .045;
            return renderPart(p, 'e' + i, y, h);
        })}

    </>;
}

// -----------------------------------------------------------------------------
// 05. Instrument rendering and movement
// -----------------------------------------------------------------------------

function Instrument({ kind, position, config, selected, mode, unit, select, commit, onDraft, show, cut }) {

    const ref = useRef(null), dragging = useRef(false), tube = kind === 'tube';

    const direction = new Vector3(...position).normalize();

    if (!direction.lengthSq())
        direction.set(1, 0, 0);

    const q = new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), direction);

    const c = palette[kind];

    return <>

        <group
            ref={ref}
            position={position}
            onClick={e => {
                e.stopPropagation();
                if (!dragging.current)
                    select(kind);
            }}
        >

            <group quaternion={q}>

                <group scale={unit}>

                    {tube && <>

                        <Cylinder r1={.39} r2={.30} h={.42} y={.21} color="#9eabb8" />

                        <Cylinder r1={.52} r2={.43} h={.22} y={.54} color={c} />

                        <mesh position={[0, 1.39, 0]}>
                            <boxGeometry args={[1.0, 1.48, .9]} />
                            <meshStandardMaterial color="#647585" roughness={.6} />
                        </mesh>

                        <mesh position={[0, 2.18, 0]}>
                            <boxGeometry args={[1.04, .10, .94]} />
                            <meshStandardMaterial color="#334454" roughness={.75} />
                        </mesh>

                        {[-.33, 0, .33].map(x => <mesh key={x} position={[x, 1.57, .46]}>
                            <boxGeometry args={[.09, .62, .025]} />
                            <meshStandardMaterial color="#293844" roughness={.85} />
                        </mesh>)}

                        <Cylinder r1={.20} h={.05} y={-.035} color={c} metal={0} />

                    </>}

                    {selected && <mesh position={[0, .03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
                        <ringGeometry args={[.95, 1.0, 64]} />
                        <meshBasicMaterial color={c} side={2} transparent opacity={.85} />
                    </mesh>}

                </group>

                {tube
                    ? show && <TubeAccessories cfg={config} unit={unit} />
                    : <DetectorAssembly cfg={config} unit={unit} cut={cut} show={show} />}

            </group>

        </group>

        {selected && mode === 'move' && <TransformControls
            object={ref}
            mode="translate"
            size={.65}
            onMouseDown={() => {
                dragging.current = true;
            }}
            onObjectChange={() => {
                if (dragging.current && ref.current)
                    onDraft(ref.current.position.toArray());
            }}
            onMouseUp={() => {
                dragging.current = false;
                if (ref.current)
                    commit(kind, ref.current.position.toArray());
                onDraft(null);
            }}
        />}

    </>;
}

// -----------------------------------------------------------------------------
// 06. Component legend and dimensions
// -----------------------------------------------------------------------------

function ComponentLegend({ model, selected }) {

    const t = model.tube, d = model.detector;

    const items = selected === 'tube'
        ? [['window', 'Be window'], ['filter', 'Physical filters'], ['virtual', 'Virtual collimator']]
        : selected === 'detector'
            ? [
                ['housing', 'Housing / liner'],
                ['window', 'Window'],
                ['coll', 'Collimator'],
                ['mask', 'Mask'],
                ['filter', 'Filter']
            ]
            : [];

    const filterList = (t.g4f || []).map(f => `${materialName(f.m)} ${f.th} mm`);

    const parts = (d.parts || []).map(p => `${({ coll: 'Collimator', mask: 'Mask', filt: 'Filter' })[p.kind] || p.kind}: ${materialName(p.m)} ${p.th} mm`);

    if (!items.length)
        return null;

    return <details style={{ fontSize: 11, color: 'var(--soft)', lineHeight: 1.55 }}>

        <summary style={{ cursor: 'pointer', fontWeight: 500 }}>Component legend &amp; dimensions</summary>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px', margin: '5px 0' }}>
            {items.map(([k, label]) => <span key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <i style={{ width: 9, height: 9, borderRadius: 2, background: accessory[k] }} />
                {label}
            </span>)}
        </div>

        {selected === 'tube'
            ? <>
                <div>Window: {t.be} µm · {t.win} mm from sample</div>
                <div>Physical filters: {filterList.join(' · ') || 'None'}</div>
                <div>Virtual collimator: radius {t.collR} mm · {t.coll} mm from window</div>
                <div>SpekPy filter: {t.filter === 'none' ? 'None' : t.filter} (source calculation only; not drawn as a physical component)</div>
            </>
            : <>
                <div>Housing: {d.housing ? `${materialName(d.hmat)} · liner ${materialName(d.cmat)} · aperture ${d.ap} mm` : 'Disabled'}</div>
                {d.housing && <div>Window: {materialName(d.wmat)} · {d.wt} µm</div>}
                <div>Extra components: {parts.join(' · ') || 'None'}</div>
            </>}

    </details>;
}

// -----------------------------------------------------------------------------
// 07. Reference grid and angle guides
// -----------------------------------------------------------------------------

function ReferencePlane({ radius }) {

    const step = referenceStep(radius), n = Math.min(5, Math.floor(radius / step));

    return <>

        {Array.from({ length: n }, (_, i) => (i + 1) * step).map(r => <Line
            key={r}
            points={Array.from({ length: 97 }, (_, i) => {
                const a = i * Math.PI / 48;
                return [r * Math.cos(a), -.02, -r * Math.sin(a)];
            })}
            color="#78879a"
            transparent
            opacity={.20}
            lineWidth={1}
            depthWrite={false}
        />)}

        {[
            [[-radius, 0, 0], [-radius * .055, 0, 0]],
            [[radius * .055, 0, 0], [radius, 0, 0]],
            [[0, 0, -radius], [0, 0, -radius * .055]],
            [[0, 0, radius * .055], [0, 0, radius]]
        ].map((points, i) => <Line key={i} points={points} color="#8996a8" transparent opacity={.26} depthWrite={false} />)}

    </>;
}

function AngleGuides({ p, cfg, radius, color }) {

    const ground = [p[0], 0, p[2]], a = cfg.az * Math.PI / 180, e = cfg.elev * Math.PI / 180;

    const r = Math.min(pos(cfg.dist) * .39, radius * .26);

    const az = Array.from({ length: 49 }, (_, i) => {
        const t = a * i / 48;
        return [r * Math.cos(t), 0, -r * Math.sin(t)];
    });

    const el = Array.from({ length: 49 }, (_, i) => {
        const t = e * i / 48;
        return [r * Math.sin(t) * Math.cos(a), r * Math.cos(t), -r * Math.sin(t) * Math.sin(a)];
    });

    return <>

        <Line
            points={[O, ground, p]}
            color={color}
            dashed
            dashSize={radius * .025}
            gapSize={radius * .018}
            transparent
            opacity={.48}
            depthWrite={false}
        />

        <Line points={[O, [0, r * 1.22, 0]]} color="#8996a8" transparent opacity={.6} depthWrite={false} />

        <Line points={az} color={color} transparent opacity={.75} lineWidth={1.4} depthWrite={false} />

        <Line points={el} color={color} transparent opacity={.8} lineWidth={1.4} depthWrite={false} />

    </>;
}

// -----------------------------------------------------------------------------
// 08. Orthographic camera and orbit controls
// -----------------------------------------------------------------------------

function CameraRig({ radius, view, revision }) {

    const controls = useRef(null), { camera, size, invalidate } = useThree();
    // Orthographic camera: no instrument becomes huge just because it is closer.

    useLayoutEffect(() => {

        const aspect = Math.max(.1, size.width / Math.max(1, size.height));

        const half = radius * 1.16 * Math.max(1, 1 / aspect);

        camera.left = -half * aspect;

        camera.right = half * aspect;

        camera.top = half;

        camera.bottom = -half;

        camera.near = .01;

        camera.far = radius * 30 + 100;

        camera.updateProjectionMatrix();
        invalidate();
    }, [camera, size.width, size.height, radius, invalidate]);

    // Resizing the viewport should preserve the user's orbit, pan and zoom.
    useLayoutEffect(() => {
        camera.zoom = 1;
        const direction = view === 'top' ? [0, 1, .0001] : view === 'front' ? [0, 0, 1] : [1, .80, 1.18];

        camera.position.copy(new Vector3(...direction).normalize().multiplyScalar(radius * 3.5));

        camera.lookAt(0, 0, 0);

        camera.updateProjectionMatrix();

        if (controls.current) {

            controls.current.target.set(0, 0, 0);

            controls.current.update();

        }

        invalidate();

    }, [camera, radius, view, revision, invalidate]);

    return <OrbitControls
        ref={controls}
        makeDefault
        enableDamping={false}
        minZoom={.35}
        maxZoom={12}
        enablePan={true}
    />;
}

// -----------------------------------------------------------------------------
// 09. Complete 3D experimental setup
// -----------------------------------------------------------------------------

function Scene({ model, selected, mode, select, commit, draft, setDraft, radius, view, revision, show, cut }) {

    const s = model.sample, t = model.tube, d = model.detector;

    const tp = selected === 'tube' && draft ? draft : positionOf(t), dp = selected === 'detector' && draft ? draft : positionOf(d);

    const cfg = selected === 'tube' ? t : selected === 'detector' ? d : null;

    const active = selected === 'tube' ? tp : dp;

    const live = cfg && draft ? { ...cfg, ...(anglesOf(active, cfg.az) || {}) } : cfg;
    // Readable, consistently sized schematic symbols. Avoid overlap at small distances.

    const tubeUnit = Math.max(.4, Math.min(radius * .085, pos(t.dist) * .48));

    const detectorUnit = Math.max(.4, Math.min(radius * .085, pos(d.dist) * .48));

    const unit = Math.max(.4, Math.min(radius * .085, Math.min(pos(t.dist), pos(d.dist)) * .40));

    const w = pos(s.shape === 'rect' ? s.w : s.r * 2, 10), h = pos(s.shape === 'rect' ? s.h : s.r * 2, 10);

    const sampleScale = Math.min(1, unit * 1.75 / Math.max(w, h));

    const sw = Math.max(unit * .6, w * sampleScale), sh = Math.max(unit * .6, h * sampleScale), th = Math.min(unit * .32, Math.max(unit * .14, pos(s.t, .1) * sampleScale));

    return <>

        <ambientLight intensity={.82} />
        <hemisphereLight args={['#f5f8ff', '#657487', 1.25]} />

        <directionalLight position={[radius, radius * 1.8, radius * .8]} intensity={2.2} />
        <directionalLight position={[-radius, radius * .45, -radius]} intensity={1.25} />

        <ReferencePlane radius={radius} />

        <Line points={[tp, O]} color={palette.tube} lineWidth={2} transparent opacity={.9} />

        <Line
            points={[O, dp]}
            color={palette.detector}
            lineWidth={2}
            dashed
            dashSize={radius * .04}
            gapSize={radius * .024}
        />

        {live && <AngleGuides p={active} cfg={live} radius={radius} color={palette[selected]} />}

        <group onClick={e => {
            e.stopPropagation();
            select('sample');
        }}>

            <mesh position={[0, -th / 2, 0]}>

                {s.shape === 'rect' ? <boxGeometry args={[sw, th, sh]} /> : <cylinderGeometry args={[sw / 2, sw / 2, th, 48]} />}

                <meshStandardMaterial color={palette.sample} metalness={.15} roughness={.65} />

            </mesh>

            {selected === 'sample' && <mesh position={[0, .05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
                <ringGeometry args={[Math.hypot(sw, sh) / 2 + .2, Math.hypot(sw, sh) / 2 + .5, 64]} />
                <meshBasicMaterial color={palette.sample} side={2} />
            </mesh>}

        </group>

        <Instrument
            kind="tube"
            config={t}
            position={tp}
            unit={tubeUnit}
            selected={selected === 'tube'}
            mode={mode}
            select={select}
            commit={commit}
            onDraft={setDraft}
            show={show}
            cut={cut}
        />

        <Instrument
            kind="detector"
            config={d}
            position={dp}
            unit={detectorUnit}
            selected={selected === 'detector'}
            mode={mode}
            select={select}
            commit={commit}
            onDraft={setDraft}
            show={show}
            cut={cut}
        />

        <CameraRig radius={radius} view={view} revision={revision} />

        <GizmoHelper alignment="bottom-right" margin={[44, 44]}>
            <GizmoViewport axisColors={['#ca707a', '#54b69a', '#769de3']} labelColor="#ffffff" scale={.65} />
        </GizmoHelper>

    </>;
}

// -----------------------------------------------------------------------------
// 10. WebGL error handling
// -----------------------------------------------------------------------------
class CanvasBoundary extends React.Component {
    state = { failed: false };
    static getDerivedStateFromError() {
        return { failed: true };
    }
    render() {
        return this.state.failed
            ? <div className="ctr">
                <b>3D preview unavailable</b>
                <p>Use the angle controls below or the sidebar.</p>
            </div>
            : this.props.children;
    }
}

// -----------------------------------------------------------------------------
// 11. Editable numeric position fields
// -----------------------------------------------------------------------------

function AngleField({ label, value, min, max, step = .1, onValue }) {

    const [editing, setEditing] = useState(false), [text, setText] = useState('');

    return <label className="geo3d-field">
        <span>
            {label}
        </span>
        <input
            type="number"
            step={step}
            min={min}
            max={max}
            value={editing ? text : fmt(value)}
            onFocus={() => {
                setText(String(fmt(value)));
                setEditing(true);
            }}
            onChange={e => setText(e.target.value)}
            onBlur={e => {
                const n = e.target.valueAsNumber;
                setEditing(false);
                if (Number.isFinite(n))
                    onValue(clamp(n, min, max));
            }}
            onKeyDown={e => {
                if (e.key === 'Enter')
                    e.currentTarget.blur();
            }}
        />
    </label>;
}

// -----------------------------------------------------------------------------
// 12. Main geometry editor and state
// -----------------------------------------------------------------------------
export default function Geometry3D({ readModel, update, choose }) {

    const [model, setModel] = useState(readModel), [selected, setSelected] = useState('tube'), [draft, setDraft] = useState(null), [mode, setMode] = useState('orbit'), [view, setView] = useState('iso'), [revision, setRevision] = useState(0);

    const [radius, setRadius] = useState(() => fitRadius(model) * 1.25);

    const [show, setShow] = useState(true), [cut, setCut] = useState(true);

    useEffect(() => {
        const refresh = () => setModel(readModel());
        window.addEventListener('xrf-geometry-change', refresh);
        refresh();
        return () => window.removeEventListener('xrf-geometry-change', refresh);
    }, [readModel]);

    useEffect(() => {
        const r = fitRadius(model);
        if (r > radius * .93)
            setRadius(r * 1.25);
    }, [model, radius]);

    const select = kind => {
        setDraft(null);
        setSelected(kind);
        if (kind === 'sample')
            setMode('orbit');
        choose(kind);
    };

    const commit = (kind, p) => {
        const a = anglesOf(p, model[kind].az);
        if (!a)
            return;
        update(kind, a);
        setModel(readModel());
    };

    const patch = (key, value) => {
        if (selected === 'sample')
            return;
        update(selected, { ...model[selected], [key]: value });
        setModel(readModel());
    };

    const cfg = selected === 'sample' ? null : model[selected], live = cfg && draft ? { ...cfg, ...(anglesOf(draft, cfg.az) || {}) } : cfg;

    const min = selected === 'tube' ? model.minTube : 5;

    const changeView = v => {
        setView(v);
        setRevision(n => n + 1);
    };

    return <div className="geo3d-editor">

        <div className="geo3d-parts" role="group" aria-label="Select instrument">

            {Object.keys(names).map(k => <button
                type="button"
                className="geo3d-part"
                key={k}
                aria-pressed={selected === k}
                onClick={() => select(k)}
            >
                <i style={{ background: palette[k] }} />
                <span>
                    <b>
                        {k === 'sample' ? model.sampleName : names[k]}
                    </b>
                    <small>
                        {k === 'sample'
                            ? `${model.sample.t} mm thick`
                            : `${fmt(model[k].dist)} mm · ${fmt(model[k].az)}° / ${fmt(model[k].elev)}°`}
                    </small>
                </span>
            </button>)}

        </div>

        <div
            style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', fontSize: 11, color: 'var(--soft)' }}
        >

            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}><input type="checkbox" checked={show} onChange={e => setShow(e.target.checked)} />Show components</label>

            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, cursor: 'pointer' }}><input
                type="checkbox"
                checked={cut}
                disabled={!show || !model.detector.housing}
                onChange={e => setCut(e.target.checked)}
            />Housing cutaway</label>

        </div>

        <FullscreenPanel className="geo3d-canvas" label="3D view">{fullscreen => <>

            <CanvasBoundary>
                <Canvas
                    orthographic
                    camera={{ position: [100, 80, 118], near: .01, far: 10000 }}
                    dpr={[1, 1.75]}
                    gl={{ antialias: true, alpha: true }}
                    frameloop="demand"
                    fallback={<div className="ctr">WebGL unavailable. Use the angle fields below.</div>}
                >
                    <Scene
                        model={model}
                        selected={selected}
                        mode={mode}
                        select={select}
                        commit={commit}
                        draft={draft}
                        setDraft={setDraft}
                        radius={radius}
                        view={view}
                        revision={revision}
                        show={show}
                        cut={cut}
                    />
                </Canvas>
            </CanvasBoundary>

            <div className="geo3d-overlay">
                <div className="seg" aria-label="Camera view" role="group">
                    {[['iso', '3D'], ['top', 'Top'], ['front', 'Front']].map(([v, l]) => <button type="button" key={v} aria-pressed={view === v} onClick={() => changeView(v)}>
                        {l}
                    </button>)}
                </div>
                <button
                    type="button"
                    className="btn xs"
                    onClick={() => {
                        setRadius(fitRadius(model) * 1.25);
                        setRevision(n => n + 1);
                    }}
                >Fit</button>
                {fullscreen}
            </div>

            <div className="geo3d-reference">Reference rings · {fmt(referenceStep(radius))} mm spacing</div>

            <div className="geo3d-mode seg" role="group" aria-label="Interaction mode">
                <button
                    type="button"
                    aria-pressed={mode === 'orbit'}
                    onClick={() => {
                        setDraft(null);
                        setMode('orbit');
                    }}
                >Orbit</button>
                <button
                    type="button"
                    disabled={!cfg}
                    aria-pressed={mode === 'move'}
                    onClick={() => setMode('move')}
                >Move part</button>
            </div>

        </>}</FullscreenPanel>

        {live
            ? <div className="geo3d-controls">
                <div className="geo3d-controlhead">
                    <b><i style={{ background: palette[selected] }} />{names[selected]} position</b>
                    <span>Scattering angle {fmt(180 - separation(selected === 'tube' ? live : model.tube, selected === 'detector' ? live : model.detector))}°</span>
                </div>
                <div className="geo3d-fields">
                    <AngleField
                        key={selected + 'dist'}
                        label="Distance (mm)"
                        value={live.dist}
                        min={min}
                        max={10000}
                        onValue={v => patch('dist', v)}
                    />
                    <AngleField
                        key={selected + 'az'}
                        label="Azimuth (°)"
                        value={live.az}
                        min={0}
                        max={360}
                        onValue={v => patch('az', v)}
                    />
                    <AngleField
                        key={selected + 'el'}
                        label="Elevation (°)"
                        value={live.elev}
                        min={0}
                        max={180}
                        onValue={v => patch('elev', v)}
                    />
                </div>
                <div className="geo3d-sliders">
                    <label>
                        <span>Azimuth</span>
                        <input
                            type="range"
                            aria-label="Azimuth"
                            min={0}
                            max={360}
                            step={1}
                            value={live.az}
                            onChange={e => patch('az', e.target.valueAsNumber)}
                        />
                    </label>
                    <label>
                        <span>Elevation</span>
                        <input
                            type="range"
                            aria-label="Elevation"
                            min={0}
                            max={180}
                            step={1}
                            value={live.elev}
                            onChange={e => patch('elev', e.target.valueAsNumber)}
                        />
                    </label>
                </div>
            </div>
            : <p className="dv">Sample is fixed at the origin. Edit its dimensions in the sidebar.</p>}

        {show && <ComponentLegend model={model} selected={selected} />}

        <p className="geo3d-note">{mode === 'move'
            ? 'Drag the axis handles to reposition the selected part.'
            : 'Drag to orbit · scroll to zoom · click a part to select.'} Elevation 90° is horizontal. Reference positions are in mm; accessory thicknesses and detector component offsets are schematic.</p>

    </div>;
}