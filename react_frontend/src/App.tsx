import { useEffect, useState } from 'react';
import { startPrototype } from './prototype.jsx';
import { initializeSession } from './backendApi.js';
import { useQuota } from './useResults.js';
import { duration } from './results.js';

function Brand({mobile=false}: {mobile?:boolean}) {
  return <a className="home" href="#home" title="Back to welcome page" aria-label="RoboAI XRF Simulator, back to welcome page"><span className={mobile?'logo sm':'logo'}><img src="/roboai_logo_bear.png" alt="RoboAI"/></span>{mobile?<b>XRF Simulator</b>:<span className="prod"><small>ROBOAI</small><b>XRF Simulator</b></span>}</a>;
}
function Sidebar() {
  return <aside className="sb" id="sb" aria-label="Parameters"><div className="sbh"><Brand/><button className="ib" id="helpBtn" type="button" aria-pressed="false" aria-label="Show all hints" title="Show all hints" data-ic="book"/><button className="ib xm" id="sbClose" type="button" aria-label="Close parameters panel" data-ic="x"/></div><div className="sbb" id="side"/><div className="sbf"><div className="ask" id="rstAsk" hidden><span>Reset parameters to defaults? Your runs, custom materials and saved response settings will be kept.</span><div className="nav2"><button type="button" className="btn pri sm" id="rstYes">Reset</button><button type="button" className="btn sm" id="rstNo">Cancel</button></div></div><div className="rstat" id="rstat" aria-live="polite"/><div className="runrow"><button className="ib bd" id="rstBtn" type="button" aria-label="Reset parameters to defaults" title="Reset parameters to defaults" aria-expanded="false" aria-controls="rstAsk" data-ic="reset"/><button className="runb" id="runBtn" type="button">Run</button></div></div></aside>;
}
function MobileBar(){return <div className="mbar"><button className="mb" id="sbOpen" type="button" aria-controls="sb" aria-expanded="false"><span data-ic="sliders"/>Parameters</button><Brand mobile/><button className="runb sm" id="runBtn2" type="button">Run</button></div>}
function DailyQuota() {
    const { data, error, loading, refresh } = useQuota();
    return <span className="daily-quota">
        {error ? <span>Quota unavailable · {error}</span> : data ?
            <span>Daily quota · <b>{duration(data.remaining_seconds)}</b> left of {duration(data.limit_seconds)} · {duration(data.used_seconds)} used</span>
            : <span>Loading daily quota…</span>}
        <button type="button" className="lnk" onClick={refresh} disabled={loading}
            aria-label="Refresh daily quota">{error ? 'Retry' : 'Refresh'}</button>
    </span>;
}

let initialized = false;

export default function App() {

    const [sessionStatus, setSessionStatus] = useState("Connecting");

    const [sessionMessage, setSessionMessage] = useState(
        "Establishing backend session..."
    );


    // Initialize the existing frontend interface
    useEffect(() => {

        const timer = window.setTimeout(() => {

            if (!initialized) {
                initialized = true;
                startPrototype(undefined);
            }

        }, 0);

        return () => window.clearTimeout(timer);

    }, []);


    // Create or restore the backend user session
    useEffect(() => {

        let mounted = true;

        async function connectSession() {

            try {

                const data = await initializeSession();

                if (!mounted) return;

                setSessionStatus("Connected");

                setSessionMessage(`Signed in as ${data.user.role}`);

            } catch (error) {

                if (!mounted) return;

                setSessionStatus("Connection failed");

                setSessionMessage(
                    error instanceof Error
                        ? error.message
                        : "Unable to connect to backend"
                );

                console.error("Authentication failed:", error);

            }
        }

        void connectSession();

        return () => {
            mounted = false;
        };

    }, []);


    return (
        <>
            <div className="app">

                <Sidebar />

                <div className="scrim" id="scrim" />

                <div className="mw">

                    <MobileBar />

                    <div className="preview-notice" role="status">

                        <strong>{sessionStatus}</strong>

                        <span>{sessionMessage}</span>
                        {sessionStatus === "Connected" && <DailyQuota />}

                    </div>

                    <main id="main">
                        <div id="view" />
                    </main>

                </div>

            </div>

            <div
                className="toast"
                id="toast"
                role="status"
                aria-live="polite"
            />
        </>
    );
}