from fastapi import APIRouter, Body
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
import logging
from datetime import datetime, timezone
from models import ToolResponse  # Import shared models

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/operator_decision", tags=["OperatorDecision"])


class OperatorDecisionToolRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    proposal: str = Field(
        ...,
        description="The AI proposal details that require review by the human operator.",
    )


class OperatorDecisionToolResponse(ToolResponse):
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


@router.post(
    "/operatordecisiontool",
    description="Collects and returns the human operator's decision along with any necessary feedback or modification instructions.",
    operation_id="OperatorDecisionTool",
)
def OperatorDecisionTool(
    request: OperatorDecisionToolRequest = Body(
        ..., description="Request parameters with the AI proposal details."
    )
) -> OperatorDecisionToolResponse:
    try:
        logger.info(f"Received operator decision request: {request}")
        proposal_text = request.proposal.lower()
        # Simulate operator decision based on keywords in the proposal text.
        if "modify" in proposal_text:
            decision = "modified"
            modifications = (
                "Operator indicated changes are necessary to refine the action plan."
            )
            comments = (
                "Proposed modifications require additional inspection of the issue."
            )
        elif "escalate" in proposal_text:
            decision = "escalated"
            modifications = None
            comments = "Operator escalated the issue due to potential risks identified in the proposal."
        else:
            decision = "approved"
            modifications = None
            comments = "Operator approved the proposal as-is."

        operator_id = "operator_demo"  # Simulated operator identifier
        timestamp = datetime.now(timezone.utc).isoformat()

        response = OperatorDecisionToolResponse(
            error=False,
            details="",
            decision=decision,
            modifications=modifications,
            comments=comments,
            operator_id=operator_id,
            timestamp=timestamp,
        )
        logger.info(f"Operator decision response: {response}")
        return response
    except Exception as e:
        logger.error("Error in OperatorDecisionTool: " + str(e))
        # In error case, return a response with error flag set to True.
        fallback_response = OperatorDecisionToolResponse(
            error=True,
            details=str(e),
            decision="approved",  # Default fallback decision; required field must be populated.
            modifications=None,
            comments=None,
            operator_id=None,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        return fallback_response
