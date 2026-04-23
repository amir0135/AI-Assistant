from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Literal


# This model represents a generic tool response,
# including an error flag and details about any error that occurred.
class ToolResponse(BaseModel):
    error: bool = Field(default=True, description="Indicates if an error occurred")
    details: str = Field(..., description="Details about the error")


# Model representing a time window for context filtering,
# e.g., 15 minutes before and 10 minutes after an alarm event.
class TimeWindow(BaseModel):
    before: str = Field(
        ..., description="Time duration before the alarm event, e.g., '15m'"
    )
    after: str = Field(
        ..., description="Time duration after the alarm event, e.g., '10m'"
    )


# Input model for context aggregation.
# It supports a basic alarm_id along with optional fields such as sensors to focus on and a context time window.
class ContextAggregationInput(BaseModel):
    alarm_id: str = Field(
        ..., description="A unique identifier for the alarm or anomaly event."
    )
    focus_sensors: List[str] = Field(
        default_factory=list,
        description="List of sensors to focus on for data aggregation. Empty list means all sensors.",
    )
    context_time_window: str = Field(
        default="",
        description="Time window description for context data aggregation around the alarm event, e.g. '15m before, 10m after'. Empty string means default window.",
    )


# Model representing a single system log entry.
class SystemLogEntry(BaseModel):
    timestamp: str = Field(
        ..., description="Timestamp of the log entry in ISO 8601 format."
    )
    source: str = Field(
        ..., description="Source of the log entry, e.g., sensor or system identifier."
    )
    message: str = Field(..., description="Log message content.")


# Output model from the context aggregator.
# Contains aggregated context data along with any errors encountered.
class ContextAggregationOutput(BaseModel):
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
        ...,
        description="Asset metadata, location information, configuration details, etc.",
    )
    anomalies: List[str] = Field(
        ..., description="List of detected anomalies in addition to the alarm."
    )
    errors: List[str] = Field(
        ..., description="List of errors or issues noted during context aggregation."
    )


# Input model for the AI Reasoning agent.
# Expects the aggregated context as a string (either structured text or serialized JSON).
class AIReasoningInput(BaseModel):
    context: str = Field(
        ...,
        description="Aggregated context information as a string or serialized JSON.",
    )


# Output model for the AI Reasoning agent.
# Contains AI-generated classification, severity, root causes, recommended actions, and a rationale.
class AIReasoningOutput(BaseModel):
    classification: str = Field(
        ...,
        description="Brief category of the detected issue, e.g., 'Temperature Overheat'.",
    )
    severity: str = Field(
        ...,
        description="Severity level of the issue, e.g., 'Critical', 'High', 'Medium', 'Low'.",
    )
    root_causes: List[str] = Field(
        ..., description="List of identified or suspected root causes based on context."
    )
    recommended_actions: List[str] = Field(
        ..., description="List of actionable recommended steps for remediation."
    )
    rationale: str = Field(
        ...,
        description="Concise explanation of the reasoning process and evidence from the context.",
    )


# Model capturing the human operator's decision on the AI-generated proposal.
class OperatorDecision(BaseModel):
    decision: Literal["approved", "modified", "escalated"] = Field(
        ..., description="Operator's decision on the AI proposal."
    )
    modifications: str = Field(
        default="",
        description="Details of modifications if the operator chooses to modify the plan.",
    )
    comments: str = Field(
        default="", description="Comments or rationale from the operator."
    )
    operator_id: str = Field(
        default="", description="Identifier of the operator making the decision."
    )
    timestamp: str = Field(
        ..., description="Timestamp of when the decision was made in ISO 8601 format."
    )


# Input model for the Operations Executor agent.
# Contains the type of action (approved, modified, escalated) and details regarding execution.
class OperationsExecutionRequest(BaseModel):
    action_type: Literal["approved", "modified", "escalated"] = Field(
        ..., description="The type of action to execute."
    )
    details: str = Field(
        ...,
        description="Additional instructions or details necessary for executing the action.",
    )


# Model representing the summary of executed operations.
class ExecutionSummary(BaseModel):
    decision: Literal["approved", "modified", "escalated"] = Field(
        ..., description="The decision made by the operator."
    )
    actions_performed: List[str] = Field(
        ..., description="List of actions or steps executed by the operations executor."
    )
    modifications_or_notes: str = Field(
        ...,
        description="Explanation of any modifications from the standard plan, or additional notes.",
    )
    outcome: str = Field(
        ...,
        description="Result of the executed actions, e.g., 'completed successfully', 'escalated to L2 support', etc.",
    )
    next_steps: str = Field(
        ..., description="Any subsequent steps required following execution."
    )


# Response model from the Operations Executor agent.
class OperationsExecutionResponse(BaseModel):
    execution_summary: ExecutionSummary = Field(
        ..., description="Summary of the operations execution details."
    )


# Input model for the External Coordinator agent.
# Contains information for external communication based on the outcome branch.
class ExternalCoordinationRequest(BaseModel):
    branch_type: Literal["approved", "modified", "escalated"] = Field(
        ...,
        description="The outcome branch from operations that determines external coordination.",
    )
    communication_details: str = Field(
        ...,
        description="Details and instructions for external communication, such as ticket content or notification details.",
    )


# Response model for the External Coordinator agent.
class ExternalCoordinationResponse(BaseModel):
    branch_type: Literal["approved", "modified", "escalated"] = Field(
        ..., description="The branch type used for external coordination."
    )
    action_taken: str = Field(
        ...,
        description="Detailed description of the action taken by the external coordinator.",
    )
    external_systems_contacted: List[str] = Field(
        ..., description="Names or endpoints of the external systems contacted."
    )
    communication_sent: str = Field(
        ..., description="The communication content sent to external systems."
    )
    response_received: str = Field(
        ..., description="Response or confirmation received from external systems."
    )
    errors_or_updates: str = Field(
        default="",
        description="Any errors encountered or updates during external coordination.",
    )


# Input model for the Resolution Logger agent.
# Captures a comprehensive log message detailing all process events, decisions, and communications.
class ResolutionLogRequest(BaseModel):
    log_message: str = Field(
        ..., description="A comprehensive log message summarizing the entire process."
    )


# Example of an in-memory repository class to store and manage aggregated context data.
class ContextRepository:
    def __init__(self):
        self.data: List[ContextAggregationOutput] = []

    def add(self, item: ContextAggregationOutput) -> None:
        self.data.append(item)

    def get_all(self) -> List[ContextAggregationOutput]:
        return self.data

    def find_by_alarm_id(self, alarm_id: str) -> Optional[ContextAggregationOutput]:
        for item in self.data:
            if item.alarm_id == alarm_id:
                return item
        return None

    def update(self, alarm_id: str, new_item: ContextAggregationOutput) -> bool:
        for index, item in enumerate(self.data):
            if item.alarm_id == alarm_id:
                self.data[index] = new_item
                return True
        return False

    def delete_by_alarm_id(self, alarm_id: str) -> None:
        self.data = [item for item in self.data if item.alarm_id != alarm_id]


# Seed repository instance with sample data.
# This sample matches a simple alarm detection input.
sample_context = ContextAggregationOutput(
    alarm_id="ALARM-20240615-0001",
    timestamp="2024-06-15T10:16:35Z",
    sensors={"temperature": 67.2, "vibration": 3.5, "pressure": 12.6},
    system_logs=[
        SystemLogEntry(
            timestamp="2024-06-15T10:16:32Z",
            source="PLC1",
            message="Sensor threshold exceeded",
        )
    ],
    system_status={"operating_mode": "RUN", "last_maintenance": "2024-06-01T09:00:00Z"},
    metadata={"asset_id": "MACHINE-003", "location": "Plant A/Line 2"},
    anomalies=["Temperature spike", "Pressure dip"],
    errors=[],
)

context_repository = ContextRepository()
context_repository.add(sample_context)
