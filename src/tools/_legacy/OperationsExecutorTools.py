from fastapi import APIRouter, Body
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Dict, Literal, Optional
import logging

# Import shared models from the provided models file
from models import (
    ToolResponse,
    OperationsExecutionRequest,
    ExecutionSummary,
)

router = APIRouter(prefix="/operations_executor", tags=["OperationsExecutor"])

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Response model for the ExecuteActionsTool tool.
# Inherits from the shared ToolResponse and adds an execution_summary field.
class ExecuteActionsToolResponse(ToolResponse):
    execution_summary: ExecutionSummary = Field(
        ..., 
        description="Summary of the operations execution details."
    )

@router.post(
    "/execute_actions_tool",
    description="Executes internal operations tasks (approved actions, modifications, or escalations) based on the operator's decision.",
    operation_id="execute_actions_tool"
)
def ExecuteActionsTool(
    request: OperationsExecutionRequest = Body(
        ...,
        description="Request containing the action_type ('approved', 'modified', or 'escalated') and additional details for executing the operation."
    )
) -> ExecuteActionsToolResponse:
    try:
        logger.info(f"ExecuteActionsTool received input: {request}")
        
        if request.action_type == "approved":
            actions = [
                "Initiated work order for AI-recommended replacement",
                "Notified maintenance team",
                "Confirmed completion of replacement procedure"
            ]
            modifications = "No modifications; followed AI-recommended plan as approved"
            outcome = "Completed successfully"
            next_steps = "Close ticket and notify external coordination system"
        
        elif request.action_type == "modified":
            actions = [
                "Scheduled delayed replacement for night shift",
                "Allocated backup sensor from storage",
                "Added pre-maintenance inspection to work order"
            ]
            # Include the details provided by the operator in the modifications note
            modifications = "Plan modified per operator instructions: " + request.details
            outcome = "Tasks scheduled; pending execution on night shift"
            next_steps = "Update operator with progress; notify external systems after completion"
        
        elif request.action_type == "escalated":
            actions = [
                "Collected all incident data and logs",
                "Forwarded case to engineering team",
                "Prepared summary for customer success manager notification"
            ]
            modifications = "Escalation initiated due to incomplete root cause analysis: " + request.details
            outcome = "Escalation in progress"
            next_steps = "Await engineering team input; update operator and external systems once resolved"
        
        else:
            raise ValueError("Invalid action_type provided.")
        
        summary = ExecutionSummary(
            decision=request.action_type,
            actions_performed=actions,
            modifications_or_notes=modifications,
            outcome=outcome,
            next_steps=next_steps
        )
        
        result = ExecuteActionsToolResponse(
            error=False,
            details="Execution successful",
            execution_summary=summary
        )
        logger.info(f"ExecuteActionsTool output: {result}")
        return result

    except Exception as e:
        logger.error(f"Error in ExecuteActionsTool: {str(e)}")
        fallback_summary = ExecutionSummary(
            decision=request.action_type if request and hasattr(request, "action_type") else "unknown",
            actions_performed=[],
            modifications_or_notes=f"Error encountered: {str(e)}",
            outcome="failed",
            next_steps="Investigate error"
        )
        return ExecuteActionsToolResponse(
            error=True,
            details=str(e),
            execution_summary=fallback_summary
        )