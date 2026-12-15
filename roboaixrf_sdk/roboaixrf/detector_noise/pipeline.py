
import pandas as pd 
import uproot
import math
from .noise_function import broaden_energy,calculate_channel_yield_and_se
import matplotlib.pyplot as plt
# from .xray_tube import get_flu
import numpy as np 
import h5py
from pathlib import Path
import json
import tempfile
import os
from numba import njit

@njit
def generate_sample_photon_chunk(
    current_time,
    live_time,
    chunk_size,
    detecotr_rate,
    spectrum_probability,
    mca_channels,
    offset_min_energy,
    detector_gain,
):
    if chunk_size <= 0 or detecotr_rate <= 0:
        raise ValueError("chunk_size and detector rate must be positive")

    # Generate arrival times BEFORE filtering.
    all_times = current_time + np.cumsum(
        np.random.exponential(
            1.0 / detecotr_rate,
            size=chunk_size,
        )
    )

    if all_times[-1] >= live_time:
        next_time = live_time
    else:
        next_time = all_times[-1]

    time_chunk = all_times[all_times <= live_time]

    spectrum_cdf = np.cumsum(spectrum_probability)
    spectrum_cdf /= spectrum_cdf[-1]

    sampled_channels = np.searchsorted(
        spectrum_cdf,
        np.random.random(len(time_chunk)),
        side="right",
    )

    sampled_energy = (
        offset_min_energy
        + (
            sampled_channels
            + np.random.random(len(time_chunk))
        ) * detector_gain
    ).astype(np.float32)

    return next_time, time_chunk, sampled_channels, sampled_energy
@njit
def pile_up_chunk(photon_times_chunk,photon_energies_chunk,pile_up_window,pulse_is_active,current_pulse_time,current_pulse_energy):
    
    number_of_photons=len(photon_times_chunk)
    
    if len(photon_times_chunk)!=len(photon_energies_chunk):
        raise ValueError("Photon_time_chunk and photon energies chunk must have same length")
    
    finished_energy=np.empty(number_of_photons)
    
    finished_time=np.empty(number_of_photons)
    
    number_of_finished_photons=0
    
    for photon_index in range(number_of_photons):
        
        photon_time=photon_times_chunk[photon_index]
        
        photon_energy=photon_energies_chunk[photon_index]
        
        if not pulse_is_active:
        
            pulse_is_active=True
        
            current_pulse_energy=photon_energy
        
            current_pulse_time=photon_time
        
            continue

        if (photon_time-current_pulse_time)<pile_up_window:
        
            current_pulse_energy+=photon_energy
        
            continue
        
        output_index=number_of_finished_photons
        
        finished_energy[output_index]=current_pulse_energy
        
        finished_time[output_index]=current_pulse_time
        
        number_of_finished_photons+=1
        
        current_pulse_time=photon_time
        
        current_pulse_energy=photon_energy
        
    finished_time=finished_time[:number_of_finished_photons]
    
    finished_energy=finished_energy[:number_of_finished_photons]
    
        
    return finished_time,finished_energy,pulse_is_active,current_pulse_time,current_pulse_energy
        
            


@njit    
def apply_pileup(pile_up_array,sampling_channel_array,number_of_arrival_photon,chunk_size,pile_up_window,mca_channel,
                 offset_min_energy,offset_max_energy,fwhm,fwhm_energy,fano_factor,pair_creation_energy_ev):
    final_bin_count=np.zeros(mca_channel,dtype=np.int64)
    final_bin_energy = np.linspace(
        offset_min_energy,
        offset_max_energy,
        mca_channel + 1,
    )


    full_no_chunk=int(number_of_arrival_photon//chunk_size)
    start_index=0
    pulse_is_active=False
    current_pulse_energy=0.0
    current_pulse_time=0.0
    for start_index in range(0, number_of_arrival_photon, chunk_size):
        end_index = min(
            start_index + chunk_size,
            number_of_arrival_photon,
        )
        tempo_pile_up=pile_up_array[start_index:end_index]
        tempo_sample_channel=sampling_channel_array[start_index:end_index]
        tempo_energy=tempo_sample_channel[:,1]
        (finished_time,finished_energy,
         pulse_is_active,current_pulse_time,current_pulse_energy)=pile_up_chunk(tempo_pile_up,tempo_energy,pile_up_window=pile_up_window,pulse_is_active=pulse_is_active,current_pulse_energy=current_pulse_energy,current_pulse_time=current_pulse_time)
        
        smeared_pileup_energy=broaden_energy(
            fwhm_ev=fwhm,
            fwhm_energy_kev=fwhm_energy,
            fano_factor=fano_factor,
            pair_creation_energy_ev=pair_creation_energy_ev,
            measured_energy_kev=finished_energy
        )
        count, _ = np.histogram(
            smeared_pileup_energy,
            bins=mca_channel,
            range=(offset_min_energy, offset_max_energy),
        )
        for channel in range(mca_channel):
            final_bin_count[channel]+=count[channel]    
    if pulse_is_active:
        smeared_energy = broaden_energy(
            np.array([current_pulse_energy]), fwhm, fwhm_energy,
            fano_factor, pair_creation_energy_ev,
        )
        count, _ = np.histogram(
            smeared_energy, bins=mca_channel,
            range=(offset_min_energy, offset_max_energy),
        )
        final_bin_count += count
    return final_bin_count,final_bin_energy        


@njit
def set_rng_seed(seed):
    """
    Seed the numba global RNG used by the arrival-time and broadening loops.
    (Python-side np.random.seed does NOT propagate into jit-compiled code.)
    """
    np.random.seed(seed)


def apply_detectornoise(
    root_path,
    beam_on,
    number_of_photon,
    live_time,
    pile_up_window,
    fwhm,
    fwhm_energy,
    detector_zero_offset,
    detector_gain,
    fano_factor=0.115,
    pair_creation_energy_ev=3.6,
    mca_channels=2048,
    chunk_size=3000000,
    number_of_buckets=64,
    seed=None,
):
    offset_min_energy=detector_zero_offset
    offset_max_energy=offset_min_energy+(mca_channels*detector_gain)
    print("Starting ROOT reduction", flush=True)
   
    (channel_wise_detector_yield,
    se_channel_wise_detector,
    spectrum_detector_yield,
    se_spectrum_detector)=calculate_channel_yield_and_se(
        root_path=root_path,
        beam_on=beam_on,
        offset_min_energy=offset_min_energy,
        offset_max_energy=offset_max_energy,
        detector_gain=detector_gain,
        mca_channel=mca_channels,
        chunk_size=chunk_size,
        number_of_buckets=number_of_buckets
    )
    print("ROOT reduction finished", flush=True)

    scaled_spectrum=channel_wise_detector_yield*number_of_photon
    
    channel_center_energy=offset_min_energy+(np.arange(mca_channels)+0.5)*detector_gain
    negative_mask=channel_center_energy<0
    scaled_spectrum[negative_mask]=0
    
    excepted_total_photon_count=np.sum(scaled_spectrum)
    
    if not np.isfinite(live_time) or live_time <= 0:
        raise ValueError("live_time must be finite and positive.")
    if not np.all(np.isfinite(scaled_spectrum)) or np.any(scaled_spectrum < 0):
        raise ValueError("Spectrum values must be finite and nonnegative.")
    
    if not np.isfinite(excepted_total_photon_count) or excepted_total_photon_count <= 0:
        raise ValueError("Expected photon count must be finite and positive.")
    detector_rate_s=excepted_total_photon_count/live_time
    detector_rate_us=detector_rate_s/1_000_000

    live_time_us=live_time*1_000_000
    if detector_rate_s<=0:
        raise ValueError("Detector rate must be greater than zeros")


    if seed is not None:
        set_rng_seed(int(seed))

    print("Generating arrival times", flush=True)
    print(
        f"Expected detector photons: {excepted_total_photon_count:,.0f}",
        flush=True,
    )
    print(
        f"Arrival-time file: approximately "
        f"{excepted_total_photon_count * 8 / 1e9:.2f} GB",
        flush=True,
    )
    current_time=0
    scaled_spectrum_probability=scaled_spectrum/excepted_total_photon_count

    current_time=0
    pulse_is_active=False
    current_pulse_time=0
    current_pulse_energy=0
    final_bin_count=np.zeros(mca_channels,dtype=np.int64)
    final_bin_energy = np.linspace(
        offset_min_energy,
        offset_max_energy,
        mca_channels + 1,
    )
    batch=0
    while current_time<live_time_us:
        
        current_time,time_chunk,sampled_channels_chunk,sampled_energy_chunk=generate_sample_photon_chunk(current_time=current_time,live_time=live_time_us,chunk_size=chunk_size,
                                     detecotr_rate=detector_rate_us,
                                     spectrum_probability=scaled_spectrum_probability,
                                     mca_channels=mca_channels,
                                     offset_min_energy=offset_min_energy,
                                     detector_gain=detector_gain)
        
        (finished_time,finished_energy,
         pulse_is_active,current_pulse_time,
         current_pulse_energy)=pile_up_chunk(time_chunk,sampled_energy_chunk,pile_up_window=pile_up_window,pulse_is_active=pulse_is_active,
                      current_pulse_time=current_pulse_time,current_pulse_energy=current_pulse_energy)
         
        smeared_energy=broaden_energy(
             fwhm_energy_kev=fwhm_energy,
             fwhm_ev=fwhm,
             fano_factor=fano_factor,
             pair_creation_energy_ev=pair_creation_energy_ev,
             measured_energy_kev=finished_energy
         )
        count,_=np.histogram(
            smeared_energy,
            bins=mca_channels,
            range=(offset_min_energy,offset_max_energy)
        )
        for channel in range(mca_channels):
            final_bin_count[channel]+=count[channel]
        
        batch+=1
        
        if batch % 10 == 0:
            progress = 100.0 * current_time / live_time_us
            print(f"Generation progress: {progress:.1f}%") 
    if pulse_is_active:
        smeared_energy = broaden_energy(
            fwhm_energy_kev=fwhm_energy,
            fwhm_ev=fwhm,
            fano_factor=fano_factor,
            pair_creation_energy_ev=pair_creation_energy_ev,
            measured_energy_kev=np.array(
                [current_pulse_energy], dtype=np.float64
            ),
        )

        count, _ = np.histogram(
            smeared_energy,
            bins=mca_channels,
            range=(offset_min_energy, offset_max_energy),
        )

        final_bin_count += count
        pulse_is_active = False
            
                   
    return (
        final_bin_count,
        (final_bin_energy[:-1] + final_bin_energy[1:]) / 2.0,
        scaled_spectrum,
        channel_wise_detector_yield,
        se_channel_wise_detector,
        spectrum_detector_yield,
        se_spectrum_detector,
    )
def save_file(path:str,energy:np.ndarray,preprocessing_count:np.ndarray,original_scaled_count:np.ndarray):
    directory=Path(path)
    
    with open(directory/"updated_config.json","r",encoding="utf-8") as f:
        config=json.load(f)
        
    json_text=json.dumps(config,indent=4)
    with h5py.File(directory/"simulation.h5","w") as h5_file:
        string_dtype=h5py.string_dtype(encoding="utf-8")
        h5_file.create_dataset("meta_data",data=json_text,dtype=string_dtype)
        spectrum_group=h5_file.create_group("spectrum")
        
        spectrum_group.create_dataset(
            "energy_kev",
            data=energy
        )
        
        spectrum_group.create_dataset("preprocessing_count",data=preprocessing_count)
        
        spectrum_group.create_dataset("original_scaled_count",data=original_scaled_count)
        
    
    return path
        
if __name__=="__main__":
    
    d1=130-30
    d2=30
    radius=((0.15*(d1+d2)/d2))/10
    
    area=np.pi*(radius**2)
    
    energy,flu,photo=get_flu(
        voltage=50,
        anode_degree=15,
        anode_target_material="W",

        mas=0.5,
        filters=[{"element":"Al","thickness_mm":0.001}],
        source_to_tube_collimator_mm=1,
        tube_type="reflection",
        target_thickness_um=0
    )
    total_photon=photo*area 
    print(total_photon)
        
    count, energy_center, scaled_count, avg_channel, se_channel,spectrum_se = apply_detectornoise(
        root_path=r"/home/minmyatngwe/xrf_pip/runs/full_xrf_example/simulation.root",
        beam_on=10000000,
        number_of_photon=total_photon,
        fwhm=140,
        fwhm_energy=5.9,
        live_time=30,
        pile_up_window=0.1,
        detector_zero_offset=0,
        detector_gain=0.025
    )

    average_count_un=((spectrum_se/np.sum(avg_channel))*1)
    # 1. Scale standard error to match scaled_count!
    scaled_se = se_channel * total_photon

    fig, ax = plt.subplots(1, 2, figsize=(14, 6))

    # Left Plot: Raw Scaled Count
    ax[0].step(energy_center, scaled_count, where="mid")
    ax[0].set_title("Scaled Counts")

    # Right Plot: Spectrum + Scaled Standard Error Band
    ax[1].step(energy_center, scaled_count, where="mid", color='blue', label='Scaled Count')
    ax[1].fill_between(
        energy_center,
        scaled_count - scaled_se,
        scaled_count + scaled_se,
        step="mid",
        alpha=0.3,
        color='green',
        label='±1 Standard Error'
    )
    ax[1].set_title(f"Scaled Counts with Uncertainty {np.sum(avg_channel)}+-{average_count_un}")
    ax[1].legend()

    plt.tight_layout()
    plt.show()
