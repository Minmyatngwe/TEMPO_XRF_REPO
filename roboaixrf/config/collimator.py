from pydantic import BaseModel, model_validator

from .geometry import Geometry
from .material import Material
from .placement import Placement


class Collimator(BaseModel):
    name: str
    material: Material
    placement: Placement
    geometry: Geometry

    @model_validator(mode="after")
    def validate_collimator_geometry(self):
        if self.geometry.aperture_shape not in {"Rectangular", "Circular"}:
            raise ValueError("Collimator geometry must have an aperture.")
        return self
