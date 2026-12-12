from pydantic import BaseModel, Field, ConfigDict


class NoiseParameters(BaseModel):

    model_config = ConfigDict(extra="forbid")

    current_ma: float = Field(
        gt=0, allow_inf_nan=False
    )

    live_time_s: float = Field(
        gt=0, allow_inf_nan=False
    )

    fwhm_ev: float = Field(
        gt=0, allow_inf_nan=False
    )

    fwhm_energy_kev: float = Field(
        gt=0, allow_inf_nan=False
    )

    pile_up_window_us: float = Field(
        ge=0, allow_inf_nan=False
    )

    detector_gain_kev: float = Field(
        ge=0.001, allow_inf_nan=False
    )

    detector_zero_offset: float = Field(
        ge=-1, allow_inf_nan=False
    )

    fano_factor: float = Field(
        ge=0, allow_inf_nan=False
    )

    pair_creation_energy_ev: float = Field(
        gt=0, allow_inf_nan=False
    )

    mca_channels: int = Field(ge=1)

    chunk_size: int = Field(ge=1)

    number_of_buckets: int = Field(ge=1)
    

class RemoteNoiseRequest(NoiseParameters):

    parent_simulation_id: int = Field(ge=1)

    file_name: str = Field(
        min_length=1,
        max_length=100
    )


class NoiseRequest(RemoteNoiseRequest):

    uuid: str

    user_id: int = Field(ge=1)

    folder_name: str

    remaining_minutes: int = Field(ge=1)


class NoiseSubmission(NoiseParameters):

    simulation_id: int = Field(ge=1)

    file_name: str