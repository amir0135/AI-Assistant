"""Run evaluations using the new Azure AI Projects API."""

import asyncio
import json
import logging
import os
import time
import yaml
import aiofiles

from azure.identity.aio import AzureDeveloperCliCredential
from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import AgentKind
from openai.types.responses import ResponseOutputItem
from openai.types.eval_create_params import DataSourceConfigCustom
from openai.types.evals.create_eval_jsonl_run_data_source_param import (
    CreateEvalJSONLRunDataSourceParam,
    SourceFileContent,
    SourceFileContentContent,
)
from azure.monitor.opentelemetry import configure_azure_monitor
from rich.logging import RichHandler
from utils import load_azd_env, SampleInputDefinition, Config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[RichHandler()],
)
logging.getLogger("azure").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

load_azd_env()

config = Config()  # type: ignore

configure_azure_monitor(connection_string=config.APPLICATIONINSIGHTS_CONNECTIONSTRING)


# Data source configuration for custom evaluation schema
data_source_config = DataSourceConfigCustom(
    {
        "type": "custom",
        "item_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "anyOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "object"}},
                    ]
                },
                "response": {
                    "anyOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "object"}},
                    ]
                },
                "tool_definitions": {
                    "anyOf": [
                        {"type": "object"},
                        {"type": "array", "items": {"type": "object"}},
                    ]
                },
            },
            "required": ["query", "response"],
        },
        "include_sample_schema": True,
    }
)

# Testing criteria for evaluations
testing_criteria = [
    {
        "type": "azure_ai_evaluator",
        "name": "intent_resolution",
        "evaluator_name": "builtin.intent_resolution",
        "initialization_parameters": {
            "deployment_name": f"{config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME}"
        },
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "task_adherence",
        "evaluator_name": "builtin.task_adherence",
        "initialization_parameters": {
            "deployment_name": f"{config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME}"
        },
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "task_completion",
        "evaluator_name": "builtin.task_completion",
        "initialization_parameters": {
            "deployment_name": f"{config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME}"
        },
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "coherence",
        "evaluator_name": "builtin.coherence",
        "initialization_parameters": {
            "deployment_name": f"{config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME}"
        },
        "data_mapping": {"query": "{{item.query}}", "response": "{{item.response}}"},
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_selection",
        "evaluator_name": "builtin.tool_selection",
        "initialization_parameters": {
            "deployment_name": f"{config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME}"
        },
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_output_utilization",
        "evaluator_name": "builtin.tool_output_utilization",
        "initialization_parameters": {
            "deployment_name": f"{config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME}"
        },
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
]

orchestrator_instructions = """
You are the orchestrator agent for a process.
Your role is to coordinate the execution of other agents based on the user ask.
You will receive a user ask and you will decide which agents to invoke based on the ask.
You will use the tools provided by the connected agents to fulfill the user ask.
DO NOT respond directly or execute any actions yourself, just orchestrate the other agents.
DO NOT invent new agents or tools, only use the ones provided by the connected agents.
DO NOT fake answers or provide general information.
DO leverage connected agents descriptions to understand their capabilities.
DO NOTE some asks may require multiple agents to be invoked.
MAKE SURE to include all details from user ask to connected agents/tools. YOU MUST ensure they have full information provided.
"""


async def list_inputs() -> list[SampleInputDefinition]:
    """
    List all inputs from the local '../../src/inputs' directory.

    Returns:
        list[SampleInputDefinition]: A list of input definitions loaded from YAML files.
    """
    base_dir = os.path.join(os.path.dirname(__file__), "../../src/inputs")
    logger.debug(f"Reading input files from: {base_dir}")

    inputs_defs: list[SampleInputDefinition] = []

    if not os.path.exists(base_dir):
        logger.warning(f"Inputs directory does not exist: {base_dir}")
        return inputs_defs

    for file_name in os.listdir(base_dir):
        if file_name.endswith((".yaml", ".yml")):
            logger.debug(f"Reading input definition file: {file_name}")
            file_path = os.path.join(base_dir, file_name)
            async with aiofiles.open(file_path, mode="r", encoding="utf-8") as f:
                content = await f.read()
            data = yaml.safe_load(content)
            input_def = SampleInputDefinition(**data)
            inputs_defs.append(input_def)
            logger.debug("Loaded an input definition from local folder.")

    logger.info(f"Total inputs loaded: {len(inputs_defs)}")
    return inputs_defs


async def run_agent(
    project_client: AIProjectClient, input_text: str, agent_name: str = "orchestrator"
):
    """
    Run the specified agent with the given input text using the OpenAI conversations API.

    Args:
        project_client (AIProjectClient): The AIProjectClient instance for the Azure AI Project.
        input_text (str): The input text to process.
        agent_name (str): The name of the agent to run (default: "orchestrator").

    Returns:
        Tuple of (agent, input_text, response).
    """
    logger.info(f"Running agent '{agent_name}' with input: {input_text[:100]}...")
    oai_client = project_client.get_openai_client()

    logger.info(f"Creating conversation thread for agent '{agent_name}'")
    thread = await oai_client.conversations.create()

    logger.info(f"Retrieving agent '{agent_name}'")
    agent = (await project_client.agents.get(agent_name)).versions.latest

    logger.info(f"Creating response for conversation {thread.id}")
    response = await oai_client.responses.create(
        conversation=thread.id,
        input=input_text,
        extra_body={"agent": {"name": agent_name, "type": "agent_reference"}},
    )

    logger.info(f"Agent '{agent_name}' run completed successfully")
    return (agent, input_text, response)


async def get_agent_tool_definitions(
    project_client: AIProjectClient, agent_name: str = "orchestrator"
):
    """Get tool definitions in the agent message schema format.

    Returns flat dicts with name, description, parameters (no 'type' wrapper).
    See: https://learn.microsoft.com/azure/ai-foundry/how-to/develop/agent-evaluate-sdk
    """
    tool_definitions = []
    async for agent in project_client.agents.list(kind=AgentKind.PROMPT):
        latest = agent.versions.latest
        tool_definitions.append(
            {
                "name": agent.name,
                "description": latest.description or agent.name,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "The task to be executed by the agent",
                        }
                    },
                },
            }
        )

    return tool_definitions


def convert_output_to_agent_messages(output_items: list[ResponseOutputItem]):
    """Convert response output items to agent message schema format.

    Uses the format expected by Azure AI evaluators where content
    is a list of typed dicts (tool_call, tool_result, text).
    See: https://learn.microsoft.com/azure/ai-foundry/how-to/develop/agent-evaluate-sdk
    """
    import json as json_module

    result = []
    for item in output_items:
        if hasattr(item, "type"):
            if item.type == "function_call":
                # Parse arguments from JSON string to dict
                try:
                    args = (
                        json_module.loads(item.arguments)
                        if isinstance(item.arguments, str)
                        else item.arguments
                    )
                except (json_module.JSONDecodeError, TypeError):
                    args = {"raw": item.arguments}
                result.append(
                    {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "tool_call",
                                "tool_call_id": item.call_id,
                                "name": item.name,
                                "arguments": args,
                            }
                        ],
                    }
                )
            elif item.type == "function_call_output":
                # Tool result format
                output = item.output or ""
                try:
                    tool_result = (
                        json_module.loads(output) if isinstance(output, str) else output
                    )
                except (json_module.JSONDecodeError, TypeError):
                    tool_result = output
                result.append(
                    {
                        "role": "tool",
                        "tool_call_id": item.call_id,
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_result": tool_result,
                            }
                        ],
                    }
                )
            elif item.type == "message":
                # Text message format
                content_text = ""
                if hasattr(item, "content") and item.content:
                    for content_item in item.content:
                        if hasattr(content_item, "text"):
                            content_text += content_item.text
                if content_text:
                    result.append(
                        {
                            "role": "assistant",
                            "content": [{"type": "text", "text": content_text}],
                        }
                    )
        else:
            result.append(
                {
                    "role": "assistant",
                    "content": [{"type": "text", "text": str(item)}],
                }
            )
    return result


async def run_evals_internal(
    project_client: AIProjectClient,
    inputs: list[SampleInputDefinition],
    agent_name: str = "orchestrator",
):
    """
    Run evaluations for the specified agent over provided inputs.

    Args:
        project_client: The AIProjectClient instance.
        inputs: List of sample input definitions.
        agent_name: The agent to evaluate.

    Returns:
        The evaluation run result.
    """
    tasks = [
        run_agent(
            project_client,
            f"Process this input: {test_input.input}\n\n\nExpected outcome: {test_input.description}",
            agent_name=agent_name,
        )
        for test_input in inputs
    ]

    runs = await asyncio.gather(*tasks)

    tool_definitions = await get_agent_tool_definitions(project_client)

    contents = [
        SourceFileContentContent(
            item={
                "query": [
                    {"role": "system", "content": orchestrator_instructions},
                    {
                        "role": "user",
                        "content": [{"type": "text", "text": input_text}],
                    },
                ],
                "response": convert_output_to_agent_messages(
                    run.output if isinstance(run.output, list) else [run.output]
                ),
                "tool_definitions": tool_definitions,
            }
        )
        for (agent, input_text, run) in runs
    ]

    # Log contents to file for debugging
    trace_dir = os.path.join(os.path.dirname(__file__), "../../logs")
    os.makedirs(trace_dir, exist_ok=True)
    with open(
        os.path.join(trace_dir, f"eval_contents_{int(time.time())}.json"), "w"
    ) as f:
        json.dump(
            [{"item": content["item"]} for content in contents],
            f,
            indent=2,
            default=str,
        )
    logger.info(f"Logged eval contents to {trace_dir}")

    logger.info("Creating Evaluation")
    client = project_client.get_openai_client()

    # Find existing eval or create a new one
    eval_object = None
    async for eval_item in await client.evals.list():
        if (
            eval_item.metadata
            and eval_item.metadata.get("tl-default") == "true"
            and eval_item.metadata.get("schema_version") == "v2"
        ):
            eval_object = eval_item
            break

    if eval_object is None:
        eval_object = await client.evals.create(
            name="Process end-to-end evaluation over sample inputs",
            metadata={"tl-default": "true", "schema_version": "v2"},
            data_source_config=data_source_config,
            testing_criteria=testing_criteria,  # type: ignore
        )

    # Create evaluation run
    eval_run_response = await client.evals.runs.create(
        eval_id=eval_object.id,
        name="generated sample inputs",
        metadata={},
        data_source=CreateEvalJSONLRunDataSourceParam(
            type="jsonl",
            source=SourceFileContent(
                type="file_content",
                content=contents,
            ),
        ),
    )

    # Wait for evaluation to complete
    while True:
        run = await client.evals.runs.retrieve(
            run_id=eval_run_response.id, eval_id=eval_object.id
        )
        if run.status == "completed" or run.status == "failed":
            break
        time.sleep(5)
        logger.info("Waiting for eval run to complete...")

    logger.info(f"Eval run completed with status: {run.status}")
    return run


async def run_evals():
    """
    Run evaluations for the process using local sample inputs.
    """
    logger.info("Running evaluations")

    project_endpoint = config.AZURE_AI_PROJECT_ENDPOINT

    async with AIProjectClient(
        credential=AzureDeveloperCliCredential(),
        endpoint=project_endpoint,
    ) as project_client:
        logger.info("Loading sample inputs for evaluation")
        inputs = await list_inputs()

        if not inputs:
            logger.warning("No sample inputs found. Skipping evaluation.")
            return None

        return await run_evals_internal(project_client, inputs, "orchestrator")


if __name__ == "__main__":
    asyncio.run(run_evals())
