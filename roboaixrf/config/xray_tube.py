from pydantic import BaseModel, model_validator, ValidationInfo,ConfigDict,Field,validate_call
from .placement import Placement
from .material import Material
from .filter import Filter,SpekpyFilter
from .window import TubeWindow
from pathlib import Path
import numpy as np
import pandas as pd


class TubePlacement(BaseModel):
    """
    Defines the geometric placement parameters of an X-ray tube
    relative to the sample.

    Parameters
    ----------
    focal_spot_to_sample_distance_mm : float
        Distance from the X-ray tube focal spot to the sample in millimeters.
    
    tube_window_to_sample_distance_mm : float
        Distance from the tube window to the sample in millimeters.

    elevation_deg : float
        Elevation angle of the X-ray tube relative to the sample in degrees.

    azimuth_deg : float
        Azimuth angle of the X-ray tube around the sample in degrees.
    """

    focal_spot_to_sample_distance_mm: float
    tube_window_to_sample_distance_mm:float
    elevation_deg: float
    azimuth_deg: float
    
    def __str__(self):
        return f"TubePlacement({super().__str__()})"
class XRayTube(BaseModel):
    
    """
    Configuration model for an X-ray tube used in an XRF simulation.

    The model contains the physical operating parameters of the tube,
    its placement relative to the sample, the virtual collimator geometry,
    tube window, and optional filters.

    XRayTube objects must be created using the `create()` class method.
    The tube window and filters can be added afterwards using the
    corresponding setter methods.

    Parameters
    ----------
    name : str
        Name used to identify the X-ray tube.

    current_ma : float
        Tube current in milliamperes.

    voltage_kv : float
        Tube operating voltage in kilovolts.

    anode_angle_deg : float
        Anode angle in degrees.

    anode_symbol : str
        Chemical symbol of the anode target material.

    focal_spot_diameter_mm : float
        Diameter of the X-ray tube focal spot in millimeters.

    tube_collimator_radius_mm : float
        Radius of the virtual tube collimator in millimeters.

    tube_window_to_virtual_collimator_distance_mm : float
        Distance from the tube window to the virtual collimator
        in millimeters.

    tube_window_to_sample_distance_mm : float
        Distance from the tube window to the sample in millimeters.

    placement : Placement
        Placement configuration defining the tube position and orientation.
    """

    model_config = ConfigDict(validate_assignment=False)
    tube_window:TubeWindow|None=None
    name:str 
    tube_filters_geant4:list[Filter]=Field(default_factory=list)
    tube_filter_spekpy:list[SpekpyFilter]=Field(default_factory=list)
    tube_type:str|None="reflection"
    target_thickness_um:float|None=0
    
    
    placement:Placement
    current_ma: float | None = Field(default=None,gt=0,allow_inf_nan=False)
    voltage_kv: float | None = Field(default=None,gt=0,allow_inf_nan=False)
    anode_angle_deg: float | None = Field(default=None,gt=0,allow_inf_nan=False)
    anode_symbol: str | None = None

    focal_spot_diameter_mm: float=Field(gt=0,allow_inf_nan=False)
    tube_window_to_virtual_collimator_distance_mm: float=Field(gt=0,allow_inf_nan=False)
    tube_collimator_radius_mm: float=Field(gt=0,allow_inf_nan=False)
    tube_window_to_sample_distance_mm: float=Field(gt=0,allow_inf_nan=False)

    spectrum_file_path: str | None = None
    is_spekpy_tube: bool = True
    @model_validator(mode="before")
    @classmethod
    def only_allowed_factory(cls, data, info: ValidationInfo):

        if not info.context or not info.context.get("factory"):
            raise ValueError(
                "Create XRayTube using "
                "XRayTube.create() or XRayTube.read_spectrum()"
            )

        return data
    def validate_complete(self):
        
        if self.tube_window is None:
            raise ValueError(
                "Tube window is missing. "
                "Create a TubeWindow and add it to the tube."
            )
        
        
        return self 

    def model_post_init(self, __context):
        """
        Perform additional validation after Pydantic initialization.
        """

        if self.tube_collimator_radius_mm <= 0:
            raise ValueError(
                "Virtual tube collimator radius must be greater than 0"
            )

        # These parameters only exist/are relevant for a SpekPy tube.
        if self.is_spekpy_tube:
            spekpy_target_mat = [
                "Cr",
                "Cu",
                "Mo",
                "Rh",
                "Ag",
                "W",
                "Au",
            ]

            if self.anode_symbol not in spekpy_target_mat:
                raise ValueError(
                    f"Unsupported SpekPy anode target: "
                    f"'{self.anode_symbol}'. "
                    f"Supported targets are: "
                    f"{', '.join(spekpy_target_mat)}."
                )

    @classmethod
    @validate_call
    def read_spectrum(
        cls,
        spectrum_file_path: str | Path,
        name: str,
        focal_spot_diameter_mm: float,
        tube_collimator_radius_mm: float,
        tube_window_to_virtual_collimator_distance_mm: float,
        tube_placement: TubePlacement,
    ):

        path = Path(spectrum_file_path).resolve()

        if not path.is_file():
            raise ValueError(
                f"Spectrum file does not exist: {path}"
            )

        placement = Placement.face_sample(
            distance_mm=(
                tube_placement.focal_spot_to_sample_distance_mm
            ),
            elevation_deg=tube_placement.elevation_deg,
            azimuth_deg=tube_placement.azimuth_deg,
        )

        return cls.model_validate(
            {
                "name": name,
                "spectrum_file_path": str(path),
                "focal_spot_diameter_mm": focal_spot_diameter_mm,
                "tube_collimator_radius_mm": tube_collimator_radius_mm,
                "tube_window_to_virtual_collimator_distance_mm": (
                    tube_window_to_virtual_collimator_distance_mm
                ),
                "tube_window_to_sample_distance_mm": (
                    tube_placement.tube_window_to_sample_distance_mm
                ),
                "placement": placement,
                "is_spekpy_tube": False
            },
            context={"factory": True}
        )
    @classmethod
    @validate_call

    def create(cls,name:str,current_ma:float,voltage_kv:float,anode_angle_deg:float,anode_symbol:str,focal_spot_diameter_mm:float,tube_collimator_radius_mm:float,
               tube_window_to_virtual_collimator_distance_mm:float,
                tube_placement:TubePlacement):
        
        """
        Create and configure an X-ray tube.

        The tube position is defined relative to the sample using the
        supplied `TubePlacement`. The resulting placement is configured
        so that the X-ray tube faces the sample.

        Parameters
        ----------
        name : str
            Name of the X-ray tube.

        current_ma : float
            Tube current in milliamperes.

        voltage_kv : float
            Tube voltage in kilovolts.

        anode_angle_deg : float
            X-ray tube anode angle in degrees.

        anode_symbol : str
            Chemical symbol of the anode target material.

        focal_spot_diameter_mm : float
            Diameter of the tube focal spot in millimeters.

        tube_collimator_radius_mm : float
            Radius of the virtual tube collimator in millimeters.

        tube_window_to_virtual_collimator_distance_mm : float
            Distance from the tube window to the virtual collimator
            in millimeters.

        tube_placement : TubePlacement
            Tube placement parameters relative to the sample.

        Returns
        -------
        XRayTube
            Configured X-ray tube instance.

        Raises
        ------
        ValueError
            If the configured collimator distance is incompatible with
            the focal-spot-to-sample distance.
        """

        
        placement=Placement.face_sample(distance_mm=tube_placement.focal_spot_to_sample_distance_mm,elevation_deg=tube_placement.elevation_deg,azimuth_deg=tube_placement.azimuth_deg)
        
        if(tube_placement.focal_spot_to_sample_distance_mm<tube_window_to_virtual_collimator_distance_mm):
            raise ValueError("Collimator distance from sample should not be greater than focal spot to sample")
        return cls.model_validate(
            {
                "name": name,
                "current_ma": current_ma,
                "voltage_kv": voltage_kv,
                "anode_angle_deg": anode_angle_deg,
                "anode_symbol": anode_symbol,
                "focal_spot_diameter_mm": focal_spot_diameter_mm,
                "tube_collimator_radius_mm": tube_collimator_radius_mm,
                "tube_window_to_sample_distance_mm": (
                    tube_placement.tube_window_to_sample_distance_mm
                ),
                "placement": placement,
                "tube_window_to_virtual_collimator_distance_mm": (
                    tube_window_to_virtual_collimator_distance_mm
                )
            },
            context={"factory": True}
        )
    @validate_call
    def set_window(self,value:TubeWindow):
        """
        Attach a tube window to the X-ray tube.

        Parameters
        ----------
        value : TubeWindow
            Tube window configuration to assign to the tube.
        """

        self.tube_window=value
    @validate_call
    def add_filter_geant4(self,filter:Filter):
        """
        Add a physical Geant4 filter in front of the X-ray tube window.

        The filter placement must reference `tube_window`, ensuring that
        the filter is positioned relative to the tube window.

        Parameters
        ----------
        filter : Filter
            Geant4 filter to add.

        Raises
        ------
        ValueError
            If the filter was not configured using a placement referenced
            to the tube window.
        """


        if filter.placement.position.reference!="tube_window":
            raise ValueError("tube filter placement must be created using Placement.in_front_of_tube_window")
        self.tube_filters_geant4.append(filter)
    @validate_call
    def add_filter_spekpy(self,value:dict):
        """
        Add a SpekPy filter to the X-ray tube spectrum.

        Parameters
        ----------
        value : dict
            Filter configuration containing:

            - `element`: chemical symbol of the filter material.
            - `thickness_mm`: filter thickness in millimeters.
        """

        obj=SpekpyFilter(element=value["element"],thickness_mm=value["thickness_mm"])
        self.tube_filter_spekpy.append(obj)
        
    
    def to_dict(self):
        return self.model_dump(exclude_none=True)
    
    def __str__(self):
        return f"XrfTube({super().__str__()})"
    
    
    def _read(self, file_path: str | Path):
        file_path = Path(file_path).resolve()

        if not file_path.is_file():
            raise ValueError(
                f"Spectrum file does not exist: {file_path}"
            )

        if file_path.suffix.lower() not in {
            ".csv",
            ".txt",
            ".dat",
        }:
            raise ValueError(
                "Spectrum file must be .csv, .txt or .dat"
            )

        # Supports:
        # 3.0,1.25e6
        # 3.0;1.25e6
        # 3.0    1.25e6
        # 3.0\t1.25e6
        #
        # Only the first two columns are used:
        # column 0 = energy [keV]
        # column 1 = intensity [photons/s/keV]

        df = pd.read_csv(
            file_path,
            sep=r"[\s,;]+",
            engine="python",
            header=None,
            comment="#",
        )

        df = df.dropna(
            axis=1,
            how="all",
        ).dropna(
            axis=0,
            how="all",
        )

        if df.shape[1] < 2:
            raise ValueError(
                "Spectrum file must contain at least 2 columns: "
                "energy_keV and photons/s/keV."
            )

        # Ignore column 3 and anything after it
        df = df.iloc[:, :2].copy()

        df.columns = [
            "energy_kev",
            "intensity",
        ]

        # Convert the first two columns to numbers
        df["energy_kev"] = pd.to_numeric(
            df["energy_kev"],
            errors="coerce",
        )

        df["intensity"] = pd.to_numeric(
            df["intensity"],
            errors="coerce",
        )

        # Remove rows that were not valid numeric data
        # This also allows a text header row.
        df = df.dropna(
            subset=[
                "energy_kev",
                "intensity",
            ]
        )

        if len(df) < 2:
            raise ValueError(
                "Spectrum must contain at least two valid data points."
            )

        energy_kev = df["energy_kev"].to_numpy(dtype=float)
        intensity = df["intensity"].to_numpy(dtype=float)

        if not np.all(np.isfinite(energy_kev)):
            raise ValueError("Spectrum energies must be finite.")

        if not np.all(np.isfinite(intensity)):
            raise ValueError("Spectrum intensities must be finite.")

        if np.any(energy_kev <= 0):
            raise ValueError("Spectrum energies must be greater than 0 keV.")

        if np.any(intensity < 0):
            raise ValueError("Spectrum intensities cannot be negative.")

        if not np.all(np.diff(energy_kev) > 0):
            raise ValueError(
                "Spectrum energies must be strictly increasing, with no duplicates."
            )

        return energy_kev, intensity