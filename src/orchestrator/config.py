from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load environment variables from .env file, if any
load_dotenv(override=True)


class OrchestratorConfig(BaseSettings):
    azure_openai_endpoint: str
    azure_openai_chat_deployment_name: str
    azure_openai_api_version: str
    azure_ai_project_endpoint: str


config = OrchestratorConfig()  # type: ignore
