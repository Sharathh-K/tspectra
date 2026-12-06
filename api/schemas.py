from datetime import date as Date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Probability = Annotated[float, Field(ge=0, le=1)]


class ModelInfo(BaseModel):
    name: str
    trained_on: str


class Acquisition(BaseModel):
    date: Date
    demo: bool


class RasterCatalog(BaseModel):
    field: Annotated[str, Field(min_length=1)]
    rasters: Annotated[dict[Date, Path], Field(min_length=1)]


class RiskScene(BaseModel):
    date: Date
    field: str
    source: str
    crs: Literal["EPSG:4326"]
    source_crs: str
    width: int
    height: int
    band_count: int
    pixel_area_m2: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    corners: list[tuple[float, float]]
    labels: list[Literal[0, 1] | None]
    image: str
    probabilities: list[Probability | None]
    threshold: Probability
    model: ModelInfo

    @model_validator(mode="after")
    def check_grid(self):
        size = self.width * self.height
        if min(self.width, self.height) < 1 or len(self.labels) != size or len(self.probabilities) != size:
            raise ValueError("Expected one label and probability per pixel.")
        if len(self.corners) != (self.width + 1) * (self.height + 1):
            raise ValueError("Incomplete corner grid.")
        return self
