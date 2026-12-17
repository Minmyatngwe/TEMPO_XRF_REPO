# RoboAI XRF React frontend

The Vite app uses the browser session from the project's FastAPI service. **Run** and **Apply detector noise** submit real cluster jobs when that service is connected. Both actions can consume daily quota.

## Run locally

Use Node.js 22 or later. From `react_frontend`, run

```sh
npm ci
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`. The browser origin must match the backend's `FRONTEND_URL` exactly, including the scheme, host and port. If the service expects `localhost` instead, use that hostname in the browser.

The development proxy in `vite.config.ts` forwards `/api` to `http://127.0.0.1:8080` and strips the prefix. The FastAPI app is `database.database_api:app` under `python_code/roboai_xrf_frontend`. The backend handles its own database, management node and cluster connections. For a deployed build, configure the same routing for public browser endpoints. Keep internal service keys, signing secrets and management routes out of the frontend.

## Results

1. Open **Results** and select a completed simulation. **Config** shows the stored simulation configuration.
2. Select a saved spectrum or use **Response** to specify a new spectrum name, current, live time, resolution and advanced parameters. **Apply detector noise** submits one job. Opening the page or changing the parameters does not submit a job.
3. When monitoring ends, the app checks the backend for completed results and updates the daily quota. Use **Refresh results** to check again. A completed simulation can have no spectra if a noise job has yet to complete.
4. **Before noise** overlays the scaled counts when available. **Measured** overlays a local file. **Copy CSV** copies the returned energy centers and counts. **Config → Download result JSON** saves the selected result, including the original arrays, noise parameters and parent simulation.
5. On the spectrum chart or the 3D setup viewer, use **Full screen** to expand the view. Choose **Exit full screen** or press **Escape** to return. In the 3D view, scroll to zoom, drag to orbit and use **Fit** to reset the camera.

## API contract

`src/backendApi.js` sends the session cookie with requests. `src/useResults.js` waits for `POST /auth/session`, keeps server responses in memory and cancels outdated reads. The paths below are relative to the API base, which defaults to `/api`.

| Request | Purpose |
| --- | --- |
| `GET /get_quota` | Read the daily limit, usage and remaining seconds. |
| `GET /get_completed_simulations` | Load `completed_files` with run metadata and configurations. |
| `GET /get_simulation_result/{parent_simulation_id}` | Load the completed detector-noise `spectra` for the selected run. |
| `POST /apply_detector_noise` | Submit the selected parent ID and response parameters. |
| `GET /get_current_simulation?job_type=NOISE` | Resume and monitor the active detector-noise job. |

Result reads and detector-noise submissions use the parent database `simulation_id`. Job monitoring and cancellation use the Slurm job ID. An inactive job alone does not establish success.

The setup geometry and source spectrum remain schematic previews. The Results chart uses the returned `final_energy_centers` and `final_count`. No local peak identification is performed. Home's settings import and export use the earlier preview format. Use **Config** in Results for the backend configuration.

## Verify

```sh
npm test
npm run build
```

The Node tests use mocked responses. They do not submit cluster jobs.