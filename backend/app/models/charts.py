"""Closed set of parameters shared by chart queries and workspace storage."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..config import (
    CHART_DEFAULT_DAYS,
    CHART_DEFAULT_WINDOW,
    CHART_DEFAULT_LAG,
    CHART_MAX_DAYS,
    CHART_MAX_SERIES,
    CHART_MAX_LAG,
    CHART_MAX_WINDOW,
)


class ChartParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["v1"] = "v1"
    series: list[str] = Field(min_length=1, max_length=CHART_MAX_SERIES)
    transform: Literal["raw", "base", "z", "percentile"] = "raw"
    basis: Literal["level", "difference", "return"] = "level"
    window: int = Field(CHART_DEFAULT_WINDOW, ge=2, le=CHART_MAX_WINDOW)
    lag: int = Field(CHART_DEFAULT_LAG, ge=0, le=CHART_MAX_LAG)
    days: int = Field(CHART_DEFAULT_DAYS, ge=1, le=CHART_MAX_DAYS)
    start: date | None = None
    end: date | None = None
    events: bool = True
    mode: Literal["latest", "strict", "revised", "snapshot"] = "latest"
    as_of_date: date | None = None
    snapshot_id: str | None = Field(None, pattern=r"^[a-f0-9]{32}$")

    @model_validator(mode="after")
    def validate_chart(self):
        if len(set(self.series)) != len(self.series):
            raise ValueError("duplicate_series")
        if (self.mode == "latest") != (self.as_of_date is None):
            raise ValueError("missing_or_unexpected_date")
        if (self.mode == "snapshot") != bool(self.snapshot_id):
            raise ValueError("missing_or_unexpected_snapshot")
        if (self.start is None) != (self.end is None) or (
            self.start
            and (
                self.start.year < 1900
                or not 0 <= (self.end - self.start).days < CHART_MAX_DAYS
                or (self.as_of_date and self.end > self.as_of_date)
            )
        ):
            raise ValueError("invalid_range")
        return self


class TemplateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
    favorite: bool = False
    params: ChartParams
