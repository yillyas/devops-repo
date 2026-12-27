"""
Pydantic request and response schemas for the OpsLedger API.
Validates incoming payloads for services, deployments, incidents, and load-test runs,
and shapes serialized database records returned by route handlers.
Enforces basic field bounds, status values, and UTC timestamp serialization.

"""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class ServiceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    environment: str = Field(..., min_length=1, max_length=64)
    owner: str = Field(..., min_length=1, max_length=120)


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    environment: str
    owner: str
    created_at: datetime


class DeploymentCreate(BaseModel):
    service_id: int
    version: str = Field(..., min_length=1, max_length=64)
    git_sha: str = Field(..., min_length=4, max_length=64)
    status: str = Field(default="succeeded", max_length=32)
    duration_ms: int = Field(default=0, ge=0)
    deployed_at: datetime | None = None


class DeploymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: int
    version: str
    git_sha: str
    status: str
    deployed_at: datetime
    duration_ms: int


class PaginatedDeploymentsOut(BaseModel):
    items: list[DeploymentOut]
    total: int
    limit: int
    offset: int


class IncidentCreate(BaseModel):
    service_id: int
    deployment_id: int | None = None
    severity: Literal["sev1", "sev2", "sev3", "sev4"] = "sev2"
    description: str = Field(..., min_length=1)


class IncidentUpdate(BaseModel):
    status: Literal["open", "resolved"] = "resolved"
    description: str | None = None


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: int
    deployment_id: int | None
    severity: str
    description: str
    status: str
    opened_at: datetime
    resolved_at: datetime | None


class LoadTestCreate(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=128)
    deployment_id: int
    scenario: str = Field(..., min_length=1, max_length=120)
    achieved_rps: float = Field(..., ge=0)
    p95_ms: float = Field(..., ge=0)
    error_pct: float = Field(..., ge=0, le=100)
    duration_s: float = Field(..., gt=0)
    result: Literal["passed", "failed", "degraded"]


class LoadTestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    run_id: str
    deployment_id: int
    scenario: str
    achieved_rps: float
    p95_ms: float
    error_pct: float
    duration_s: float
    result: str
    created_at: datetime