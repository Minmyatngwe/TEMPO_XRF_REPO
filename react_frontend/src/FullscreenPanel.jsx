import { useEffect, useRef, useState } from 'react';

// Keep the same canvas or chart mounted when switching between sizes.
export default function FullscreenPanel({ className, label, children }) {
    const panel = useRef(null);
    const toggle = useRef(null);
    const [expanded, setExpanded] = useState(false);

    useEffect(() => {
        const sync = () => setExpanded(document.fullscreenElement === panel.current);
        document.addEventListener('fullscreenchange', sync);
        return () => document.removeEventListener('fullscreenchange', sync);
    }, []);

    useEffect(() => {
        if (!expanded) return;
        const button = toggle.current;
        const escape = event => {
            if (event.key === 'Escape') close();
        };
        document.addEventListener('keydown', escape);
        return () => {
            document.removeEventListener('keydown', escape);
            button.focus({ preventScroll: true });
        };
    }, [expanded]);

    function close() {
        if (document.fullscreenElement === panel.current) {
            void document.exitFullscreen();
        } else {
            setExpanded(false);
        }
    }

    async function open() {
        if (document.fullscreenEnabled) {
            try {
                await panel.current.requestFullscreen();
                return;
            } catch {
                // Embedded browsers can deny fullscreen. Fill the viewport instead.
            }
        }
        setExpanded(true);
    }

    const title = expanded ? 'Exit full screen' : 'Full screen';
    const button = <button
        ref={toggle}
        type="button"
        className="btn sm fullscreen-toggle"
        aria-label={`${title} · ${label}`}
        title={title}
        onClick={expanded ? close : open}
    >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d={expanded
                ? 'M9 3v6H3m18 0h-6V3M3 15h6v6m6 0v-6h6'
                : 'M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6'} />
        </svg>
        <span>{title}</span>
    </button>;

    return <div ref={panel} className={className + (expanded ? ' is-fullscreen' : '')}>
        {children(button)}
    </div>;
}