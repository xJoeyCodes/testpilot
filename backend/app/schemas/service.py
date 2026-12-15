from typing import Literal

from pydantic import BaseModel


class AppMetadata(BaseModel):
    name: str
    version: str
    environment: str


class HealthStatus(BaseModel):
    status: Literal["ok"] = "ok"
