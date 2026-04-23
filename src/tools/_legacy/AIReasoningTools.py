from fastapi import APIRouter, Body
from pydantic import BaseModel, Field, ConfigDict
from typing import List
import json
import logging

from models import (
    ToolResponse,
    AIReasoningInput,
    ContextAggregationOutput,
    ContextRepository,
    context_repository
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/ai_reasoning", tags=["AIReasoning"])

# Response model for the LLMReasoningTool.
class LLMReasoningToolResponse(ToolResponse):
    classification: str = Field(..., description="Brief category of the detected issue")
    severity: str = Field(..., description="Severity level of the issue (e.g., 'Critical', 'High', 'Medium', 'Low')")
    root_causes: List[str] = Field(..., description="List of identified or suspected root causes based on context")
    recommended_actions: List[str] = Field(..., description="List of actionable recommended steps for remediation")
    rationale: str = Field(..., description="Concise explanation of the reasoning process and evidence from the context")

@router.post("/llm_reasoning_tool", description="Executes AI-supported reasoning on provided context data to output classifications, severity assessments, root cause analysis, and recommended corrective actions.", operation_id="llm_reasoning_tool")
def llm_reasoning_tool(
    request: AIReasoningInput = Body(..., description="Aggregated context information as a string or serialized JSON.")
) -> LLMReasoningToolResponse:
    try:
        logger.info(f"Received context: {request.context}")

        # Attempt to parse the input context as JSON to check for an alarm_id.
        try:
            parsed_context = json.loads(request.context)
        except Exception:
            parsed_context = {}

        # If an alarm_id exists in the parsed context, try to retrieve extended details from the repository.
        if isinstance(parsed_context, dict) and "alarm_id" in parsed_context:
            alarm_id = parsed_context["alarm_id"]
            repository_item: ContextAggregationOutput = context_repository.find_by_alarm_id(alarm_id)
            if repository_item is not None:
                # Use the repository data for a more detailed context representation.
                context_text = json.dumps(repository_item.dict())
                logger.info(f"Found repository entry for alarm_id {alarm_id}: {context_text}")
            else:
                context_text = request.context
                logger.info(f"No repository entry found for alarm_id {alarm_id}. Using provided context.")
        else:
            context_text = request.context

        # Convert context text to lowercase for simple keyword analysis.
        context_lower = context_text.lower()

        # Default reasoning variables.
        classification = "General Alarm"
        severity = "Medium"
        root_causes = ["Undetermined cause due to limited context"]
        recommended_actions = ["Collect more detailed sensor data", "Consult system logs", "Engage operator for investigation"]
        rationale = "The provided context does not include sufficient details for a definitive diagnosis; further data is required."

        # Simulated reasoning based on keywords within the context.
        if "overtemperature" in context_lower or "overtemp" in context_lower:
            classification = "Temperature Overheat"
            severity = "High"
            root_causes = ["Prolonged overtemperature conditions", "Possible sensor malfunction"]
            recommended_actions = ["Reduce machine load", "Inspect cooling system", "Calibrate temperature sensor"]
            rationale = ("Temperature readings exceed safe thresholds and historical logs indicate recurring overheat conditions. "
                         "This situation likely points to operational overload or sensor drift.")
        elif "ambiguous" in context_lower:
            classification = "Unknown Alarm"
            severity = "Undetermined"
            root_causes = ["Insufficient data to determine root cause"]
            recommended_actions = ["Request additional context", "Review recent logs", "Notify operator for manual inspection"]
            rationale = "The context includes ambiguous or sparse information preventing a clear identification of the issue."
        elif "missing" in context_lower or "faulty" in context_lower:
            classification = "Sensor Data Incomplete"
            severity = "Medium"
            root_causes = ["Missing sensor readings", "Faulty sensor data"]
            recommended_actions = ["Investigate sensor connectivity", "Schedule sensor maintenance", "Validate sensor calibration"]
            rationale = ("Detected gaps or inaccuracies in sensor data indicate potential issues with sensor performance. "
                         "This impacts diagnostic accuracy and necessitates further investigation.")
        elif "maintenance" in context_lower:
            classification = "Maintenance Impact"
            severity = "Low"
            root_causes = ["Recent maintenance activity might have affected operations", "Post-maintenance configuration changes"]
            recommended_actions = ["Monitor system performance", "Verify maintenance logs", "Conduct a brief system audit"]
            rationale = "Recent maintenance activities have been noted which could influence system behavior; risks appear low."
        elif "high frequency" in context_lower:
            classification = "Frequent Alarm"
            severity = "Medium"
            root_causes = ["Repeated triggering possibly due to sensor glitches", "Intermittent operational issues"]
            recommended_actions = ["Check sensor integrity", "Review system logs for patterns", "Schedule preventive maintenance"]
            rationale = "The occurrence of multiple alarms in succession suggests intermittent issues that merit further review."
        elif "anomaly" in context_lower:
            classification = "Multiple Anomalies Detected"
            severity = "Medium"
            root_causes = ["Various slight deviations in sensor readings", "Potential early warning signs"]
            recommended_actions = ["Conduct detailed analysis", "Aggregate additional sensor data", "Adjust monitoring thresholds"]
            rationale = "The context indicates several anomalous readings, suggesting an evolving issue that requires a deeper investigation."

        result = LLMReasoningToolResponse(
            error=False,
            details="Success",
            classification=classification,
            severity=severity,
            root_causes=root_causes,
            recommended_actions=recommended_actions,
            rationale=rationale
        )
        logger.info(f"Generated reasoning result: {result}")
        return result

    except Exception as e:
        logger.error("Error in llm_reasoning_tool: " + str(e))
        return LLMReasoningToolResponse(
            error=True,
            details=str(e),
            classification="",
            severity="",
            root_causes=[],
            recommended_actions=[],
            rationale=""
        )