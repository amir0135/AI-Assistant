from fastapi import APIRouter, Body
from pydantic import Field
from typing import List, Literal
import logging

from models import (
    ToolResponse,
    ExternalCoordinationRequest,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/external_coordinator", tags=["ExternalCoordinator"])


# Response model for ExternalAPITool derived from the shared ToolResponse model.
class ExternalAPIToolResponse(ToolResponse):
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


@router.post(
    "/external_api_tool",
    description="Interfaces with external systems to execute communication tasks like ticket creation, customer notifications, or call-center alerts.",
    operation_id="ExternalAPITool",
)
def ExternalAPITool(
    request: ExternalCoordinationRequest = Body(
        ..., description="External coordination request parameters."
    )
) -> ExternalAPIToolResponse:
    """
    Processes external coordination requests.

    Depending on the branch_type provided ('approved', 'modified', or 'escalated'),
    simulates a communication task such as ticket creation, ticket update, or escalation.

    Returns:
        ExternalAPIToolResponse: A structured response containing details of the external interaction.
    """
    try:
        logger.info(f"ExternalAPITool received request: {request}")

        # Process based on branch type
        if request.branch_type == "approved":
            action_taken = (
                "Created ticket based on provided details and notified call center."
            )
            external_systems_contacted = ["TicketingSystem", "CallCenterAPI"]
            communication_sent = f"Ticket details: {request.communication_details}"
            response_received = "Ticket created and call center notified."
        elif request.branch_type == "modified":
            action_taken = "Updated existing ticket based on provided modifications."
            external_systems_contacted = ["TicketingSystem"]
            communication_sent = f"Ticket update: {request.communication_details}"
            response_received = "Ticket updated successfully."
        elif request.branch_type == "escalated":
            action_taken = "Escalated the issue and notified customer support and initiated urgent protocols."
            external_systems_contacted = ["CustomerSupport", "EscalationEndpoint"]
            communication_sent = f"Escalation message: {request.communication_details}"
            response_received = "Escalation confirmed and response pending."
        else:
            raise ValueError("Invalid branch_type provided.")

        logger.info(
            f"ExternalAPITool processed request successfully. branch_type: {request.branch_type}, "
            f"action_taken: {action_taken}, external_systems_contacted: {external_systems_contacted}, "
            f"communication_sent: {communication_sent}, response_received: {response_received}"
        )

        return ExternalAPIToolResponse(
            error=False,
            details="Operation completed successfully.",
            branch_type=request.branch_type,
            action_taken=action_taken,
            external_systems_contacted=external_systems_contacted,
            communication_sent=communication_sent,
            response_received=response_received,
            errors_or_updates=None,
        )
    except Exception as e:
        logger.error("Error in ExternalAPITool: " + str(e))
        return ExternalAPIToolResponse(
            error=True,
            details=str(e),
            branch_type=(
                request.branch_type
                if request and hasattr(request, "branch_type")
                else "unknown"
            ),
            action_taken="",
            external_systems_contacted=[],
            communication_sent="",
            response_received="",
            errors_or_updates=str(e),
        )
