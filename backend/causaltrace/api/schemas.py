"""Pydantic request/response models."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from causaltrace.bayesian.spec import CAUSES, VARIABLES


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Optional[dict | list] = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class AnomalyRunRequest(BaseModel):
    machine_id: Optional[str] = Field(None, description="Run for one machine; omit to run for all machines")


class IncidentCreate(BaseModel):
    machine_id: str = Field(..., min_length=1, max_length=40)
    start: datetime
    end: datetime
    title: Optional[str] = Field(None, max_length=200)

    @model_validator(mode="after")
    def check_window(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class InvestigationRequest(BaseModel):
    incident_id: Optional[int] = Field(None, ge=1)
    machine_id: Optional[str] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None

    @model_validator(mode="after")
    def check_target(self):
        if self.incident_id is None and not (self.machine_id and self.start and self.end):
            raise ValueError("Provide incident_id, or machine_id with start and end")
        return self


class BayesianRequest(BaseModel):
    evidence: dict[str, Optional[bool]] = Field(..., description="variable -> true / false / null (missing)")
    use_current_priors: bool = True

    @field_validator("evidence")
    @classmethod
    def known_vars(cls, v):
        unknown = [k for k in v if k not in VARIABLES]
        if unknown:
            raise ValueError(f"Unknown evidence variable(s): {unknown}. Known: {list(VARIABLES)}")
        return v


class FeedbackRequest(BaseModel):
    investigation_id: int = Field(..., ge=1)
    verdict: Literal["confirmed", "rejected"]
    actual_cause: Optional[str] = None
    notes: str = Field("", max_length=2000)
    action_taken: str = Field("", max_length=500)
    reviewer: str = Field("", max_length=100)
    update_priors: bool = True

    @field_validator("actual_cause")
    @classmethod
    def known_cause(cls, v):
        if v is not None and v not in CAUSES:
            raise ValueError(f"Unknown cause '{v}'. Known: {CAUSES}")
        return v


class DatasetOut(BaseModel):
    id: int
    name: str
    kind: str
    filename: str
    rows_accepted: int
    rows_rejected: int
    status: str
    message: Optional[str]
    is_sample: int
    uploaded_at: str
