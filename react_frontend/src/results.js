export function duration(seconds) {
    if (!Number.isFinite(seconds)) return '—';
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds / 60) % 60;
    const rest = seconds % 60;
    return [
        hours && `${hours}h`,
        minutes && `${minutes}m`,
        (rest || !seconds) && `${rest}s`
    ].filter(Boolean).join(' ');
}

// Use only the instrument response returned for this file. The editable form
// describes a future noise job and must never rescale an existing result.
export function readSpectrum(item) {
    const { file_name, spectrum, config } = item;
    const xs = spectrum?.final_energy_centers;
    const ys = spectrum?.final_count;
    if (!Array.isArray(xs) || !Array.isArray(ys) || !xs.length || xs.length !== ys.length ||
        !xs.every((e, i) => Number.isFinite(e) && (!i || e > xs[i - 1])) ||
        !ys.every(count => Number.isFinite(count) && count >= 0)) {
        throw new Error(`Invalid energy or count data for ${file_name}.`);
    }

    const total = ys.reduce((sum, count) => sum + count, 0);
    const maximum = ys.reduce((max, count) => Math.max(max, count), 0);
    const liveTime = config?.live_time ?? config?.live_time_s;
    const scaled = spectrum.scaled_count;
    const before = Array.isArray(scaled) && scaled.length === xs.length &&
        scaled.every(count => Number.isFinite(count) && count >= 0) ? scaled : null;
    return {
        item, name: file_name, config, xs, ys, before, total, maximum, liveTime,
        rate: liveTime > 0 ? total / liveTime : null,
        xmin: Math.min(0, xs[0]),
        xmax: xs[0] === 0 && xs.length === 1 ? 1 : Math.max(0, xs.at(-1))
    };
}

export function spectrumCsv({ xs, ys, before }) {
    if (before) {
        return 'energy_keV,before_noise,after_noise\n' +
            xs.map((energy, i) => `${energy},${before[i]},${ys[i]}`).join('\n');
    }
    return 'energy_keV,counts\n' + xs.map((energy, i) => `${energy},${ys[i]}`).join('\n');
}

export function noiseRequest(simulationId, name, current, x) {
    if (!Number.isSafeInteger(simulationId) || simulationId < 1) {
        throw new Error('Choose a completed simulation first.');
    }
    const fileName = name.trim();
    if (!fileName || fileName.length > 100 || /^\.|[\\/\0]/.test(fileName)) {
        throw new Error('Enter a spectrum name without a leading dot or path separators.');
    }
    if (![current, x.live, x.fwhm, x.ref, x.pair].every(v => Number.isFinite(v) && v > 0)) {
        throw new Error('Current, live time, resolution and energies must be positive.');
    }
    if (![x.pu, x.gain, x.zero, x.fano].every(Number.isFinite) ||
        x.pu < 0 || x.gain < 0.001 || x.zero < -1 || x.fano < 0) {
        throw new Error('Check the pile-up window, gain, zero offset and Fano factor.');
    }
    if (![x.ch, x.chunk, x.buckets].every(v => Number.isSafeInteger(v) && v > 0)) {
        throw new Error('Channels, chunk size and buckets must be positive integers.');
    }

    return {
        parent_simulation_id: simulationId,
        file_name: fileName,
        current_ma: current,
        live_time_s: x.live,
        fwhm_ev: x.fwhm,
        fwhm_energy_kev: x.ref,
        pile_up_window_us: x.pu,
        detector_gain_kev: x.gain,
        detector_zero_offset: x.zero,
        fano_factor: x.fano,
        pair_creation_energy_ev: x.pair,
        mca_channels: x.ch,
        chunk_size: x.chunk,
        number_of_buckets: x.buckets
    };
}