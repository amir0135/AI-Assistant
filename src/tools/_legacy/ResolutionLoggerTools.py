from fastapi import APIRouter, Body
from pydantic import Field, ConfigDict
import logging
from models import ToolResponse, ResolutionLogRequest

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

router = APIRouter(prefix="/resolution_logger", tags=["ResolutionLogger"])

# Response model for the LoggingTool endpoint.
class LoggingToolResponse(ToolResponse):
    log_message: str = Field(..., description="The log message recorded after processing the input.")

@router.post(
    "/logging_tool",
    description="Logs process details and outcomes for audit and reporting purposes.",
    operation_id="logging_tool"
)
def logging_tool(
    request: ResolutionLogRequest = Body(..., description="A comprehensive log message summarizing the entire process.")
) -> LoggingToolResponse:
    try:
        logger.info(f"Received log message: {request.log_message}")
        
        # Here we simulate the logging action.
        confirmation_message = f"Log successfully recorded: {request.log_message}"
        logger.info(confirmation_message)
        
        return LoggingToolResponse(error=False, details="", log_message=confirmation_message)
    except Exception as e:
        logger.error("Error in logging_tool: " + str(e))
        return LoggingToolResponse(error=True, details=str(e), log_message="")