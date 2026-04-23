from fastapi import APIRouter, Body
from pydantic import Field
from typing import List, Dict
import logging

from models import (
    ToolResponse,
    ContextAggregationInput,
    ContextAggregationOutput,
    SystemLogEntry,
    context_repository,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/context_aggregator", tags=["ContextAggregator"])


# Response model for FetchContextDataTool, derived from ToolResponse
class FetchContextDataResponse(ToolResponse):
    alarm_id: str = Field(
        ..., description="The original alarm or anomaly event identifier."
    )
    timestamp: str = Field(
        ...,
        description="Timestamp when the alarm or context data was generated (ISO 8601).",
    )
    sensors: Dict[str, float] = Field(
        ..., description="Key-value pairs of sensor names and their readings."
    )
    system_logs: List[SystemLogEntry] = Field(
        ..., description="List of system log entries associated with the alarm event."
    )
    system_status: Dict[str, str] = Field(
        ...,
        description="Key-value pairs representing important system status parameters.",
    )
    metadata: Dict[str, str] = Field(
        ..., description="Asset metadata, location, configuration details, etc."
    )
    anomalies: List[str] = Field(
        ..., description="List of detected anomalies in addition to the alarm."
    )
    errors: List[str] = Field(
        ..., description="List of errors or issues noted during context aggregation."
    )


@router.post(
    "/fetch_context_data",
    description="Fetches aggregated context data from sensors, logs, and databases based on an alarm event identifier.",
    operation_id="fetch_context_data",
)
def fetch_context_data(
    request: ContextAggregationInput = Body(
        ...,
        description="Request parameters for context aggregation, including alarm_id and optional context filters.",
    )
) -> FetchContextDataResponse:
    try:
        logger.info("Received fetch_context_data request: %s", request.dict())
        alarm_id = request.alarm_id

        # Simulate ambiguity if alarm_id contains 'AMBIGUOUS'
        if "AMBIGUOUS" in alarm_id:
            raise ValueError(
                "Ambiguous alarm_id: multiple matching events found. Please clarify."
            )

        # Attempt to retrieve context data from the repository if it exists
        aggregated = context_repository.find_by_alarm_id(alarm_id)
        if aggregated:
            # Make a deep copy to avoid mutating the repository's data
            aggregated = aggregated.copy(deep=True)
        else:
            # Simulate responses for known alarm_ids based on sample inputs
            if alarm_id == "ALARM-20240615-0002":
                # Alarm with missing sensor data
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T11:00:00Z",
                    sensors={"temperature": 0.0, "vibration": 3.5, "pressure": 12.6},
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T10:59:55Z",
                            source="PLC2",
                            message="Missing temperature reading detected",
                        )
                    ],
                    system_status={"operating_mode": "RUN"},
                    metadata={"asset_id": "MACHINE-004", "location": "Plant B/Line 1"},
                    anomalies=["Temperature sensor anomaly"],
                    errors=["Temperature sensor data missing"],
                )
            elif alarm_id == "ALARM-20240615-0004":
                # Alarm with maintenance activity
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T12:00:00Z",
                    sensors={"temperature": 70.0, "vibration": 3.2, "pressure": 11.8},
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T11:59:50Z",
                            source="PLC3",
                            message="Maintenance activity logged",
                        )
                    ],
                    system_status={
                        "operating_mode": "MAINTENANCE",
                        "last_maintenance": "2024-06-15T11:50:00Z",
                    },
                    metadata={
                        "asset_id": "MACHINE-005",
                        "location": "Plant C/Line 3",
                        "maintenance_info": "Replaced coolant",
                    },
                    anomalies=["Routine maintenance anomaly"],
                    errors=[],
                )
            elif alarm_id == "ALARM-20240615-0005":
                # Alarm with multiple anomalies before the event
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T12:30:00Z",
                    sensors={"temperature": 75.0, "vibration": 4.0, "pressure": 10.5},
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T12:25:00Z",
                            source="PLC1",
                            message="Temperature spike detected",
                        ),
                        SystemLogEntry(
                            timestamp="2024-06-15T12:27:00Z",
                            source="PLC1",
                            message="Pressure dip detected",
                        ),
                    ],
                    system_status={"operating_mode": "RUN"},
                    metadata={"asset_id": "MACHINE-006", "location": "Plant A/Line 4"},
                    anomalies=["Temperature spike", "Pressure dip"],
                    errors=[],
                )
            elif alarm_id == "ALARM-20240615-0006":
                # High frequency alarm
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T13:00:00Z",
                    sensors={"temperature": 68.0, "vibration": 3.8, "pressure": 12.0},
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T12:55:00Z",
                            source="PLC4",
                            message="Alarm triggered",
                        ),
                        SystemLogEntry(
                            timestamp="2024-06-15T12:58:00Z",
                            source="PLC4",
                            message="Alarm triggered again",
                        ),
                    ],
                    system_status={"operating_mode": "RUN"},
                    metadata={"asset_id": "MACHINE-007", "location": "Plant D/Line 1"},
                    anomalies=["Frequent alarms"],
                    errors=[],
                )
            elif alarm_id == "ALARM-20240615-0007":
                # Alarm event with user provided time window
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T14:00:00Z",
                    sensors={"temperature": 66.0, "vibration": 3.3, "pressure": 13.0},
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T13:59:00Z",
                            source="PLC5",
                            message="Log entry within time window",
                        )
                    ],
                    system_status={"operating_mode": "RUN"},
                    metadata={"asset_id": "MACHINE-008", "location": "Plant E/Line 2"},
                    anomalies=[],
                    errors=[],
                )
            elif alarm_id == "ALARM-20240615-0008":
                # Alarm with data errors
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T15:00:00Z",
                    sensors={"temperature": 69.0, "vibration": 3.6, "pressure": 0.0},
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T14:59:00Z",
                            source="PLC6",
                            message="Pressure sensor offline",
                        )
                    ],
                    system_status={"operating_mode": "RUN"},
                    metadata={"asset_id": "MACHINE-009", "location": "Plant F/Line 3"},
                    anomalies=["Pressure sensor error"],
                    errors=["Pressure sensor data unavailable"],
                )
            elif alarm_id == "ALARM-20240615-0009":
                # Environment specific alarm
                aggregated = ContextAggregationOutput(
                    alarm_id=alarm_id,
                    timestamp="2024-06-15T16:00:00Z",
                    sensors={
                        "temperature": 64.0,
                        "vibration": 2.5,
                        "pressure": 11.0,
                        "humidity": 85.0,
                    },
                    system_logs=[
                        SystemLogEntry(
                            timestamp="2024-06-15T15:59:00Z",
                            source="PLC7",
                            message="Outdoor sensor log entry",
                        )
                    ],
                    system_status={"operating_mode": "RUN"},
                    metadata={
                        "asset_id": "MACHINE-010",
                        "location": "Outdoor Facility",
                    },
                    anomalies=["Environmental fluctuation"],
                    errors=[],
                )
            else:
                raise ValueError("No context data available for the provided alarm_id.")

        # Apply sensor focus filtering if requested
        if request.focus_sensors:
            filtered_sensors = {
                key: value
                for key, value in aggregated.sensors.items()
                if key in request.focus_sensors
            }
            aggregated.sensors = filtered_sensors

        # Log details if a context time window is provided
        if request.context_time_window:
            logger.info(
                "Applying context time window filter: %s",
                request.context_time_window.dict(),
            )

        logger.info("Aggregated context data: %s", aggregated.dict())
        return FetchContextDataResponse(
            error=False,
            details="Context data successfully aggregated.",
            alarm_id=aggregated.alarm_id,
            timestamp=aggregated.timestamp,
            sensors=aggregated.sensors,
            system_logs=aggregated.system_logs,
            system_status=aggregated.system_status,
            metadata=aggregated.metadata,
            anomalies=aggregated.anomalies,
            errors=aggregated.errors,
        )
    except Exception as e:
        logger.error("Error in fetch_context_data: %s", str(e))
        return FetchContextDataResponse(
            error=True,
            details=str(e),
            alarm_id=request.alarm_id,
            timestamp="",
            sensors={},
            system_logs=[],
            system_status={},
            metadata={},
            anomalies=[],
            errors=[str(e)],
        )
