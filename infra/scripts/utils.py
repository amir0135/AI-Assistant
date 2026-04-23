from typing import Union
import json
from dotenv import load_dotenv
import subprocess
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class Config(BaseSettings):
    AZURE_AI_PROJECT_ENDPOINT: str
    TOOLS_URL: str
    AZURE_OPENAI_ENDPOINT: str
    AZURE_OPENAI_API_VERSION: str
    AZURE_OPENAI_CHAT_DEPLOYMENT_NAME: str
    AZURE_OPENAI_REASONING_DEPLOYMENT_NAME: str
    APPLICATIONINSIGHTS_CONNECTIONSTRING: str
    AZURE_CONTAINER_REGISTRY_ENDPOINT: str
    ORCHESTRATOR_URL: str = ""
    CONTAINER_APP_ENV_DNS_SUFFIX: str = ""
    AZURE_SEARCH_ENDPOINT: str = ""
    AZURE_STORAGE_ACCOUNT_NAME: str = ""
    KNOWLEDGE_CONTAINER_NAME: str = "knowledge"
    SUBSCRIPTION_ID: str = ""
    RESOURCE_GROUP: str = ""
    AI_SERVICES_NAME: str = ""


class AgentToolDefinition(BaseModel):
    id: str = Field(..., description="The unique identifier of the tool")
    name: str = Field(..., description="The name of the tool")
    description: str = Field(
        ..., description="A brief description of the tool's purpose"
    )
    parameters: dict = Field(..., description="The parameters for the tool")


class AgentDefinition(BaseModel):
    id: str = Field(..., description="The unique identifier of the agent")
    name: str = Field(..., description="The name of the agent")
    description: str = Field(
        ..., description="A brief description of the agent's purpose"
    )
    instructions: str = Field(..., description="The instructions for the agent")
    use_reasoning: bool = Field(
        ...,
        description="True if the agent should use a reasoning LLM to function, False otherwise",
    )
    tools: list[AgentToolDefinition] = Field(
        ..., description="A list of tools that the agent can use"
    )


class SampleInputDefinition(BaseModel):
    id: str = Field(..., description="The unique identifier of the sample input")
    description: str = Field(
        ..., description="A brief description of the sample input's purpose"
    )
    input: Union[dict, str] = Field(
        ..., description="The parameters for the sample input"
    )


def load_azd_env():
    """Get path to current azd env file and load file using python-dotenv"""
    result = subprocess.run(
        "azd env list -o json", shell=True, capture_output=True, text=True
    )
    if result.returncode != 0:
        raise Exception("Error loading azd env")
    env_json = json.loads(result.stdout)
    env_file_path = None
    for entry in env_json:
        if entry["IsDefault"]:
            env_file_path = entry["DotEnvPath"]
    if not env_file_path:
        raise Exception("No default azd env file found")
    load_dotenv(env_file_path, override=True)
