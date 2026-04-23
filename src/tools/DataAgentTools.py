"""Tool router for DataAgent — read-only structured data queries.

Exposes a minimal, agentic surface over the in-repo context repository so the
DataAgent can answer questions about alarms, asset contexts, and their history.
In production, back these with your real data sources (SQL, Log Analytics,
Cosmos DB, metrics API, etc.) — the tool contract stays the same.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from models import ContextAggregationOutput, context_repository

router = APIRouter(prefix="/data_agent", tags=["DataAgent"])


class AlarmSummary(BaseModel):
    alarm_id: str = Field(..., description="Unique alarm identifier.")
    timestamp: str = Field(..., description="ISO 8601 timestamp of the alarm.")
    asset_id: Optional[str] = Field(None, description="Associated asset id if known.")
    location: Optional[str] = Field(None, description="Asset location if known.")
    anomalies: List[str] = Field(
        default_factory=list, description="Detected anomalies."
    )


class ListAlarmsResponse(BaseModel):
    count: int = Field(..., description="Total alarms matched.")
    alarms: List[AlarmSummary] = Field(..., description="Matching alarm summaries.")


class AssetHistoryResponse(BaseModel):
    asset_id: str = Field(..., description="The asset identifier queried.")
    count: int = Field(..., description="Number of events for the asset.")
    events: List[AlarmSummary] = Field(
        ..., description="Event summaries, newest first."
    )


def _to_summary(ctx: ContextAggregationOutput) -> AlarmSummary:
    meta = ctx.metadata or {}
    return AlarmSummary(
        alarm_id=ctx.alarm_id,
        timestamp=ctx.timestamp,
        asset_id=meta.get("asset_id"),
        location=meta.get("location"),
        anomalies=list(ctx.anomalies or []),
    )


@router.get(
    "/list_alarms",
    operation_id="list_alarms",
    summary="List recent alarms",
)
def list_alarms(
    limit: int = Query(20, ge=1, le=200, description="Max alarms to return."),
    asset_id: Optional[str] = Query(None, description="Filter by asset id."),
) -> ListAlarmsResponse:
    """Return recent alarm summaries, optionally filtered by asset."""
    items = context_repository.get_all()
    if asset_id:
        items = [i for i in items if (i.metadata or {}).get("asset_id") == asset_id]
    items = sorted(items, key=lambda i: i.timestamp, reverse=True)[:limit]
    return ListAlarmsResponse(count=len(items), alarms=[_to_summary(i) for i in items])


@router.get(
    "/get_alarm_context/{alarm_id}",
    operation_id="get_alarm_context",
    summary="Fetch full context for a specific alarm",
)
def get_alarm_context(alarm_id: str) -> ContextAggregationOutput:
    """Return the full context bundle (sensors, logs, status, metadata) for an alarm."""
    ctx = context_repository.find_by_alarm_id(alarm_id)
    if ctx is None:
        return ContextAggregationOutput(
            alarm_id=alarm_id,
            timestamp="",
            sensors={},
            system_logs=[],
            system_status={},
            metadata={},
            anomalies=[],
            errors=[f"No context found for alarm_id '{alarm_id}'."],
        )
    return ctx


@router.get(
    "/get_asset_history/{asset_id}",
    operation_id="get_asset_history",
    summary="Event history for an asset",
)
def get_asset_history(
    asset_id: str,
    limit: int = Query(50, ge=1, le=500, description="Max events to return."),
) -> AssetHistoryResponse:
    """Return all known events / alarms for a given asset, newest first."""
    items = [
        i
        for i in context_repository.get_all()
        if (i.metadata or {}).get("asset_id") == asset_id
    ]
    items = sorted(items, key=lambda i: i.timestamp, reverse=True)[:limit]
    return AssetHistoryResponse(
        asset_id=asset_id,
        count=len(items),
        events=[_to_summary(i) for i in items],
    )


# rebuild 1776762898
