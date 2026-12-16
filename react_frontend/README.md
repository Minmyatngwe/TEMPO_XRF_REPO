# RoboAI XRF — React frontend migration preview

This standalone Vite project is a first migration of the supplied `index.html` from HTML templates to React. It is **not** a production-ready XRF simulator. The existing Streamlit and FastAPI applications have not been modified.

## Run locally

Use Node.js 22 or newer and npm.

```bash
npm install
npm run dev -- --host 127.0.0.1
```

Open the URL Vite prints. For a production build test:

```bash
npm run build
npm run preview
```

Do not deploy the preview as a real simulator. No network calls are made to your API. Internet access may be required to install dependencies and retrieve the original Google Fonts.

## What was converted

- `src/App.tsx`: React application shell, sidebar and mobile navigation.
- `src/prototype.jsx`: React components for the Home, Setup and Results views, reusable parameter fields, parameter groups and result tabs. Existing JavaScript controller, custom-material template, delegated DOM events, illustrative calculations and SVG plotting are retained as a transitional compatibility layer, rather than a complete React state-management rewrite.
- `src/styles.css`: original visual styling with a persistent preview warning and a temporary brand mark (the original logo asset was not supplied).
- `src/api.ts`: typed same-origin fetch helper for future integration. It is not yet used by the preview. It deliberately contains no invented endpoints or credentials.

## Install alongside the current frontend

Place the entire `xrf-react-frontend` folder inside `python_code/roboai_xrf_frontend/` on a new branch. Keep the existing Streamlit code, FastAPI files, databases, storage and management node configuration. Do not mount the repository or NAS root as public static files.

## Required before replacing Streamlit

1. Inspect the live FastAPI OpenAPI schema and existing backend authentication flow. Implement browser-safe authenticated API calls, including CSRF protection if cookie authentication is used. Never publish internal keys or JWT signing secrets in a JS bundle.
2. Replace `cfgJSON()` / `importCfg()` with exact round-trip mapping to the project's validated config schema, including units, shapes, custom materials, supported physical processes and defaults. The original prototype is not a reliable config contract.
3. Replace fake run submission, progress, cancellation, quota and local run history with real server-owned state; support refresh, multiple active jobs and failed runs. Verify ownership and quota server-side.
4. Replace approximate source and detector spectra with actual SpekPy / Geant4 / detector-noise backend results; connect 3D visualization and real uploads and downloads. Remove artificial peak analysis and illustrative count generation from the production build.
5. Replace the remaining transitional mutable global state and direct DOM updates with React state, effects, and typed components. Test the interaction model, browser compatibility, accessibility and scientific units.
6. Configure same-origin reverse proxy/static hosting so only the public web API is reachable; leave the management node private. Switch traffic only after end-to-end testing against the existing frontend.

## Verification and limitations

TypeScript/JSX syntax was checked by transpiling the source files with the available TypeScript compiler. Dependencies could not be installed and no browser or production build test was performed in the generation environment. No GitHub branch contents or current API schemas could be retrieved; no repository changes were pushed. Illustrative outputs and browser-local demo quota are clearly marked. The file should be used as a migration starting point only.

## Interactive 3D setup preview

`src/Geometry3D.jsx` replaces the 2D setup view with a local Three.js scene using React Three Fiber and Drei. Select a component, drag its translation gizmo or edit the distance/azimuth/elevation controls. OrbitControls rotates the camera independently. The existing sidebar configuration remains the source of truth. No backend calls are made. Install the new dependencies with `npm install`.

The preview assumes elevation is a polar inclination: 0° points along +Y, 90° lies in the XZ plane, and 180° points along -Y. Azimuth rotates from +X toward -Z. Confirm this convention, reference points, dimensions and transform order against actual Geant4 geometry before connecting the API. The simplified cylinder/box bodies do not represent detailed tube windows, masks, housing, collimators or physical collision checks. The demo scattering angle now uses both azimuth and elevation, not only the top-view difference. All existing demo limitations remain. The new dependencies and WebGL interaction have not been tested in a browser in this environment.

## Geometry editor v2

This version uses an orthographic camera, 3D/top/front camera presets, fit-to-view, color-coded instrument selectors, clearer schematic tube and detector models, reference rings in mm, and angle guides. The translation gizmo is visible only in Move part mode; Orbit mode leaves the scene uncluttered. Body dimensions are illustrative (not physical geometry); instrument position reference points use the original mm/angle conversion. Existing backend disconnection and angle convention caveats remain. JSX/TS syntax was checked, but the npm build and WebGL rendering have not been verified here.
