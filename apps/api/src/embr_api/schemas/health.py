"""Shapes of the data the health endpoints send back."""

from typing import Literal

from pydantic import BaseModel


class LiveResponse(BaseModel):
    """The API is running. Says nothing about the database."""

    status: Literal["ok"]


class HealthResponse(BaseModel):
    """Whether the API can do its job: it's running and its database answers."""

    status: Literal["ok", "degraded"]
    database: Literal["connected", "unavailable"]
    environment: str
    version: str
