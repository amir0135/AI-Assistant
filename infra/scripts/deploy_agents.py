"""Deploy agents to Azure AI Foundry using the new APIs."""

import json
import os
import re
from typing import Any

from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import (
    AgentDetails,
    PromptAgentDefinition,
    Tool,
    OpenApiTool,
    OpenApiFunctionDefinition,
    OpenApiAnonymousAuthDetails,
    MCPTool,
    HostedAgentDefinition,
    ProtocolVersionRecord,
    AgentProtocol,
)
from azure.identity.aio import AzureDeveloperCliCredential
from utils import load_azd_env, AgentDefinition, Config
import logging
from rich.logging import RichHandler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[RichHandler()],
)
logging.getLogger("azure").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

load_azd_env()

config = Config()  # type: ignore

SEARCH_API_VERSION = "2025-11-01-preview"


def _normalize_agent_name(agent_name: str) -> str:
    """
    Normalize agent name to meet Azure naming requirements.

    Must start and end with alphanumeric characters, can contain hyphens in the middle,
    and must not exceed 63 characters.
    """
    # Convert to lowercase and replace underscores with hyphens
    normalized = agent_name.lower().replace("_", "-")

    # Remove any characters that aren't alphanumeric or hyphens
    normalized = re.sub(r"[^a-z0-9-]", "", normalized)

    # Remove leading/trailing hyphens
    normalized = normalized.strip("-")

    # Ensure it starts and ends with alphanumeric
    normalized = re.sub(r"^-+|-+$", "", normalized)

    # Truncate to 63 characters
    normalized = normalized[:63]

    # If empty after normalization, use a default
    if not normalized:
        normalized = "agent"

    return normalized


async def list_ai_agents(project_client: AIProjectClient) -> dict[str, AgentDetails]:
    """Load existing agent definitions from the Azure AI Project.

    Returns:
        dict[str, AgentDetails]: A dictionary mapping agent names to AgentDetails.
    """
    existing_agents: dict[str, AgentDetails] = {}
    logger.info("Listing existing agents in the Azure AI Project")
    try:
        async for agent in project_client.agents.list():
            existing_agents[agent.name] = agent
        logger.info(
            "Successfully retrieved existing agents: %s", list(existing_agents.keys())
        )
    except Exception as e:
        logger.error("Failed to list existing agents: %s", str(e))
        raise
    return existing_agents


async def list_local_agents() -> list[AgentDefinition]:
    """
    List all agents in the specified folder from the local filesystem.

    Args:
        name (str): The name of the folder containing the agent definition YAML files.

    Returns:
        list[AgentDefinition]: A list of agent definitions.
    """
    import yaml
    import os

    # Construct the base directory path relative to this file
    base_dir = os.path.join(os.path.dirname(__file__), "../../src/agents")
    agents_defs: list[AgentDefinition] = []

    count = 0
    # List files in the specified directory
    for file_name in os.listdir(base_dir):
        if file_name.endswith(".agent.yaml"):
            file_path = os.path.join(base_dir, file_name)
            logger.debug(f"Reading agent definition file: {file_path}")
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            data = yaml.safe_load(content)
            agent = AgentDefinition(**data)
            agents_defs.append(agent)
            logger.debug(f"Loaded agent: {agent.name}")
            count += 1

    logger.info(f"Total agents loaded from filesystem: {count}")
    return agents_defs


async def upsert_agent(
    project_client: AIProjectClient,
    existing_agents: dict[str, AgentDetails],
    agent: AgentDefinition,
    tools: list[Tool],
):
    """
    Upsert an agent in the Azure AI Project.
    If the agent already exists, it will be updated; otherwise, a new agent will be created.

    Args:
        project_client (AIProjectClient): The AIProjectClient instance for the Azure AI Project.
        existing_agents (dict[str, AgentDetails]): A dictionary mapping normalized agent names to AgentDetails.
        agent (AgentDefinition): The agent definition to upsert.
        tools (list[Tool]): A list of tool definitions to associate with the agent.

    Returns:
        The updated or created agent.
    """
    deployment = config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME
    assert (
        deployment is not None
    ), "Deployment name must be set in environment variables"

    # Normalize agent name for Azure AI Foundry compatibility
    normalized_name = _normalize_agent_name(agent.name)

    # Check existence using normalized name (matching what's stored in Azure)
    if normalized_name in existing_agents:
        logger.info(
            "Updating existing agent: %s (normalized: %s)", agent.name, normalized_name
        )
        result = await project_client.agents.create_version(
            agent_name=normalized_name,
            definition=PromptAgentDefinition(
                model=deployment,
                instructions=agent.instructions,
                tools=tools,
            ),
            description=agent.description,
        )
        logger.debug("Agent updated: %s", agent.name)
        return result
    else:
        logger.info(
            "Creating new agent: %s (normalized: %s)", agent.name, normalized_name
        )
        new_agent = await project_client.agents.create_version(
            agent_name=normalized_name,
            definition=PromptAgentDefinition(
                model=deployment,
                instructions=agent.instructions,
                tools=tools,
            ),
            description=agent.description,
        )
        # Store with normalized name for future lookups
        existing_agents[normalized_name] = new_agent
        logger.debug("Agent created: %s", agent.name)

        return new_agent


async def load_api_tools_specs(
    tools_server_url: str, list_of_agents: list[AgentDefinition]
):
    """
    Load tools for the specified process from Azure Blob Storage.

    Args:
        process (str): The name of the process to load tools for.
        server_url (str): The base URL of the server where the tools will be hosted.
    Returns:
        dict[str, dict[str, Any]]: A dictionary containing OpenAPI schemas for each tool.
    """
    from aiohttp import ClientSession

    # Build the OpenAPI schemas for each tool
    results: dict[str, dict[str, Any]] = {}
    logger.info(f"Loading OpenAPI schemas from tools server: {tools_server_url}")
    async with ClientSession() as session:
        for agent in list_of_agents:
            openapi_url = f"{tools_server_url}/openapi/{agent.id}"

            logger.info(f"Fetching OpenAPI schema from: {openapi_url}")
            async with session.get(openapi_url) as response:
                if response.status != 200:
                    logger.error(
                        f"Failed to fetch OpenAPI schema for agent '{agent.id}': {response.status}"
                    )
                    continue

                openapi_schema = await response.json()
                # Ensure the OpenAPI schema has a server URL with HTTPS
                # This is important to avoid HTTP to HTTPS redirection issues
                openapi_schema["servers"][0]["url"] = tools_server_url.replace(
                    "http://", "https://"
                )
                # Add the OpenAPI schema to the results
                results[agent.id.lower()] = openapi_schema

            logger.info(f"Acquired OpenAPI schema for agent '{agent.id}'.")

    return results


def _detect_mcp_mode() -> bool:
    """Detect if MCP mode is enabled via tools_mode.json marker."""
    import os
    import json

    marker_path = os.path.join(os.path.dirname(__file__), "../../src/tools_mode.json")
    try:
        with open(marker_path, "r") as f:
            data = json.load(f)
        return data.get("use_mcp", False)
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def _load_kb_config() -> dict | None:
    """Load kb_config.json if it exists in the template src/ folder."""
    kb_path = os.path.join(os.path.dirname(__file__), "../../src/kb_config.json")
    try:
        with open(kb_path, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


async def _deploy_kb(
    credential: AzureDeveloperCliCredential,
    kb_config: dict,
) -> dict[str, list[Tool]]:
    """Deploy KB sources, bases, MCP connections. Returns agent_id -> list of MCPTool."""
    import aiohttp

    search_endpoint = config.AZURE_SEARCH_ENDPOINT
    if not search_endpoint:
        logger.warning("AZURE_SEARCH_ENDPOINT not set, skipping KB deployment")
        return {}

    # Extract project name from endpoint
    # e.g. https://account.cognitiveservices.azure.com/api/projects/my-project
    project_parts = config.AZURE_AI_PROJECT_ENDPOINT.rstrip("/").split("/")
    project_name = project_parts[-1]
    ai_services_name = config.AI_SERVICES_NAME

    token = await credential.get_token("https://search.azure.com/.default")
    search_token = token.token
    mgmt_tok = await credential.get_token("https://management.azure.com/.default")
    mgmt_token = mgmt_tok.token

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {search_token}",
    }

    kb_name = kb_config["kb_name"]

    # Upload KB docs to blob storage knowledge container
    if config.AZURE_STORAGE_ACCOUNT_NAME:
        from azure.storage.blob.aio import BlobServiceClient

        blob_client = BlobServiceClient(
            account_url=f"https://{config.AZURE_STORAGE_ACCOUNT_NAME}.blob.core.windows.net",
            credential=credential,
        )
        container_client = blob_client.get_container_client(
            config.KNOWLEDGE_CONTAINER_NAME
        )
        try:
            await container_client.create_container()
        except Exception:
            pass  # already exists

        knowledge_dir = os.path.join(os.path.dirname(__file__), "../../src/knowledge")
        if os.path.exists(knowledge_dir):
            for root, _, files in os.walk(knowledge_dir):
                for fname in files:
                    local_path = os.path.join(root, fname)
                    rel = os.path.relpath(local_path, knowledge_dir).replace(
                        os.sep, "/"
                    )
                    blob_path = f"{kb_name}/{rel}"
                    bc = container_client.get_blob_client(blob_path)
                    with open(local_path, "rb") as f:
                        await bc.upload_blob(f.read(), overwrite=True)
                    logger.info("Uploaded KB doc: %s", blob_path)
        await blob_client.close()

    storage_resource_id = (
        f"ResourceId=/subscriptions/{config.SUBSCRIPTION_ID}"
        f"/resourceGroups/{config.RESOURCE_GROUP}"
        f"/providers/Microsoft.Storage/storageAccounts/"
        f"{config.AZURE_STORAGE_ACCOUNT_NAME};"
    )

    # Deploy knowledge sources
    headers["Prefer"] = "return=representation"
    # Shorten kb prefix to avoid internal resource names exceeding 128 chars
    kb_prefix = kb_name[:20] if len(kb_name) > 20 else kb_name
    async with aiohttp.ClientSession() as session:
        for source in kb_config.get("sources", []):
            raw_source_name = source["source_name"]
            # Truncate source name component to keep total under ~80 chars
            max_src_len = 80 - len(kb_prefix) - len("-source") - 1  # 1 for separator
            if len(raw_source_name) > max_src_len:
                raw_source_name = raw_source_name[:max_src_len].rstrip("-")
            source_name = f"{kb_prefix}-{raw_source_name}-source"
            source_data = {
                "name": source_name,
                "description": source.get("description", ""),
                "kind": "azureBlob",
                "azureBlobParameters": {
                    "connectionString": storage_resource_id,
                    "containerName": config.KNOWLEDGE_CONTAINER_NAME,
                    "folderPath": f"{kb_name}/{source['source_name']}",
                    "ingestionParameters": {
                        "embeddingModel": {
                            "kind": "azureOpenAI",
                            "azureOpenAIParameters": {
                                "resourceUri": config.AZURE_OPENAI_ENDPOINT,
                                "deploymentId": "text-embedding-3-large",
                                "modelName": "text-embedding-3-large",
                            },
                        },
                    },
                },
            }
            url = f"{search_endpoint}/knowledgesources('{source_name}')?api-version={SEARCH_API_VERSION}"
            async with session.put(url, headers=headers, json=source_data) as resp:
                if resp.status in (200, 201, 204):
                    logger.info("Knowledge source '%s' deployed", source_name)
                else:
                    body = await resp.text()
                    if (
                        resp.status == 400
                        and "connection string cannot be changed" in body.lower()
                    ):
                        logger.warning(
                            "Source '%s' already exists, reusing", source_name
                        )
                    else:
                        logger.error(
                            "Source '%s' failed: %d %s", source_name, resp.status, body
                        )

        # Wait for indexers
        import asyncio

        def _short_source_name(src_name: str) -> str:
            max_src_len = 80 - len(kb_prefix) - len("-source") - 1
            if len(src_name) > max_src_len:
                src_name = src_name[:max_src_len].rstrip("-")
            return f"{kb_prefix}-{src_name}-source"

        for source in kb_config.get("sources", []):
            sname = _short_source_name(source["source_name"])
            indexer_name = f"{sname}-indexer"
            logger.info("Waiting for indexer '%s'...", indexer_name)
            for _ in range(30):
                url = f"{search_endpoint}/indexers/{indexer_name}/status?api-version={SEARCH_API_VERSION}"
                # Refresh token
                tok = await credential.get_token("https://search.azure.com/.default")
                h = {
                    "Authorization": f"Bearer {tok.token}",
                    "Content-Type": "application/json",
                }
                async with session.get(url, headers=h) as resp:
                    if resp.status == 404:
                        logger.warning("Indexer '%s' not found, skipping", indexer_name)
                        break
                    if resp.status == 200:
                        data = await resp.json()
                        last_result = data.get("lastResult") or {}
                        status = last_result.get("status", "")
                        if status in ("success", "transientFailure"):
                            logger.info("Indexer '%s' complete", indexer_name)
                            break
                await asyncio.sleep(10)

        # Deploy knowledge base
        token = await credential.get_token("https://search.azure.com/.default")
        headers["Authorization"] = f"Bearer {token.token}"

        source_refs = [
            {"name": _short_source_name(s["source_name"])}
            for s in kb_config.get("sources", [])
        ]
        kb_data = {
            "name": kb_name,
            "description": kb_config.get("kb_description", ""),
            "knowledgeSources": source_refs,
            "retrievalInstructions": kb_config.get("retrieval_instructions", ""),
            "models": [
                {
                    "kind": "azureOpenAI",
                    "azureOpenAIParameters": {
                        "resourceUri": config.AZURE_OPENAI_ENDPOINT,
                        "deploymentId": config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
                        "modelName": config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
                    },
                }
            ],
            "outputMode": "answerSynthesis",
        }
        url = f"{search_endpoint}/knowledgebases('{kb_name}')?api-version={SEARCH_API_VERSION}"
        async with session.put(url, headers=headers, json=kb_data) as resp:
            if resp.status in (200, 201, 204):
                logger.info("Knowledge base '%s' deployed", kb_name)
            else:
                logger.error(
                    "KB '%s' failed: %d %s", kb_name, resp.status, await resp.text()
                )

    # Create MCP connection
    mcp_url = f"{search_endpoint}/knowledgebases/{kb_name}/mcp?api-version={SEARCH_API_VERSION}"
    conn_name = f"mcp-{kb_name}"
    project_resource_id = (
        f"/subscriptions/{config.SUBSCRIPTION_ID}"
        f"/resourceGroups/{config.RESOURCE_GROUP}"
        f"/providers/Microsoft.CognitiveServices/accounts/{ai_services_name}"
        f"/projects/{project_name}"
    )
    conn_url = (
        f"https://management.azure.com{project_resource_id}"
        f"/connections/{conn_name}?api-version=2025-10-01-preview"
    )

    # Fetch search admin key for MCP connection auth
    search_service_name = search_endpoint.replace("https://", "").replace(
        ".search.windows.net", ""
    )
    admin_key_url = (
        f"https://management.azure.com/subscriptions/{config.SUBSCRIPTION_ID}"
        f"/resourceGroups/{config.RESOURCE_GROUP}"
        f"/providers/Microsoft.Search/searchServices/{search_service_name}"
        f"/listAdminKeys?api-version=2024-06-01-preview"
    )
    async with aiohttp.ClientSession() as session:
        async with session.post(
            admin_key_url,
            headers={"Authorization": f"Bearer {mgmt_token}"},
        ) as resp:
            if resp.status == 200:
                keys_data = await resp.json()
                search_admin_key = keys_data.get("primaryKey") or keys_data.get(
                    "primaryAdminKey", ""
                )
            else:
                logger.error(
                    "Failed to get search admin key: %d %s",
                    resp.status,
                    await resp.text(),
                )
                search_admin_key = ""

    conn_body = {
        "name": conn_name,
        "properties": {
            "authType": "CustomKeys",
            "category": "RemoteTool",
            "target": mcp_url,
            "isSharedToAll": True,
            "credentials": {
                "keys": {
                    "api-key": search_admin_key,
                }
            },
            "metadata": {"ApiType": "Azure"},
        },
    }
    async with aiohttp.ClientSession() as session:
        async with session.put(
            conn_url,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {mgmt_token}",
            },
            json=conn_body,
        ) as resp:
            if resp.status in (200, 201):
                logger.info("MCP connection '%s' created", conn_name)
            else:
                logger.error(
                    "MCP connection failed: %d %s", resp.status, await resp.text()
                )

    # Build agent -> MCPTool mapping
    agent_kb_tools: dict[str, list[Tool]] = {}
    kb_mcp_tool = MCPTool(
        server_label=f"kb-{kb_name}",
        server_url=mcp_url,
        require_approval="never",
        allowed_tools=["knowledge_base_retrieve"],
        project_connection_id=conn_name,
    )
    for source in kb_config.get("sources", []):
        for agent_id in source.get("agent_ids", []):
            if agent_id not in agent_kb_tools:
                agent_kb_tools[agent_id] = []
            if not any(
                t.server_label == kb_mcp_tool.server_label
                for t in agent_kb_tools[agent_id]
            ):
                agent_kb_tools[agent_id].append(kb_mcp_tool)

    return agent_kb_tools


async def deploy_agents():
    """Deploy agents to the Azure AI Project."""
    project_endpoint = config.AZURE_AI_PROJECT_ENDPOINT
    use_mcp = _detect_mcp_mode()
    if use_mcp:
        logger.info("MCP mode detected — using MCPTool for agent tool registration")

    # Load KB config if present
    kb_config = _load_kb_config()
    kb_agent_tools: dict[str, list[Tool]] = {}
    if kb_config:
        logger.info("KB config detected — deploying knowledge bases")
        async with AzureDeveloperCliCredential() as cred:
            kb_agent_tools = await _deploy_kb(cred, kb_config)

    async with AIProjectClient(
        credential=AzureDeveloperCliCredential(),
        endpoint=project_endpoint,
    ) as project_client:
        logger.info("Importing agents into Azure AI Project")

        list_of_agents = await list_local_agents()
        existing_agents = await list_ai_agents(project_client)

        tools_server_url = (
            f"https://{config.TOOLS_URL}"
            if "http" not in config.TOOLS_URL
            else config.TOOLS_URL
        )

        if not use_mcp:
            tools = await load_api_tools_specs(tools_server_url, list_of_agents)

        for agent in list_of_agents:
            agent_tools: list[Tool] = []
            if use_mcp:
                # Only attach the tools-server MCP if this agent actually has a
                # tool router exposed by the tools app. Retrieval-only agents
                # (e.g. knowledge_agent) have no router and would otherwise
                # point at a non-existent /mcp/<id> endpoint.
                probe_url = f"{tools_server_url}/openapi/{agent.id}"
                has_tools_router = False
                try:
                    from aiohttp import ClientSession

                    async with ClientSession() as _s:
                        async with _s.get(probe_url) as _r:
                            has_tools_router = _r.status == 200
                except Exception as _e:  # pragma: no cover - best effort probe
                    logger.warning(
                        "Probe for '%s' tools router failed: %s", agent.id, _e
                    )
                if has_tools_router:
                    agent_tools.append(
                        MCPTool(
                            server_label=f"{agent.id}-tools",
                            server_url=f"{tools_server_url}/mcp/{agent.id.lower()}",
                            require_approval="never",
                        )
                    )
                else:
                    logger.info(
                        "Agent '%s' has no tools router — skipping tools MCP",
                        agent.id,
                    )
            else:
                spec = tools.get(agent.id.lower())
                if spec is not None:
                    agent_tools.append(
                        OpenApiTool(
                            openapi=OpenApiFunctionDefinition(
                                name=agent.name,
                                description="",
                                spec=spec,
                                auth=OpenApiAnonymousAuthDetails(),
                            )
                        )
                    )

            # Add KB tools if this agent was assigned knowledge bases
            for kb_tool in kb_agent_tools.get(agent.id, []):
                agent_tools.append(kb_tool)

            await upsert_agent(
                project_client=project_client,
                existing_agents=existing_agents,
                agent=agent,
                tools=agent_tools,
            )

        # Deploy orchestrator as a hosted container agent
        logger.info("Upserting orchestrator agent as HostedAgentDefinition")

        acr_endpoint = config.AZURE_CONTAINER_REGISTRY_ENDPOINT.replace("https://", "")

        orchestrator_definition = HostedAgentDefinition(
            cpu="1",
            memory="2Gi",
            image=f"{acr_endpoint}/orchestrator:latest",
            container_protocol_versions=[
                ProtocolVersionRecord(protocol=AgentProtocol.RESPONSES, version="v1")
            ],
            environment_variables={
                "AZURE_OPENAI_ENDPOINT": config.AZURE_OPENAI_ENDPOINT,
                "AZURE_OPENAI_CHAT_DEPLOYMENT_NAME": config.AZURE_OPENAI_CHAT_DEPLOYMENT_NAME,
                "AZURE_OPENAI_API_VERSION": config.AZURE_OPENAI_API_VERSION,
                "AZURE_AI_PROJECT_ENDPOINT": project_endpoint,
                "APPLICATIONINSIGHTS_CONNECTION_STRING": config.APPLICATIONINSIGHTS_CONNECTIONSTRING,
            },
        )

        hosted_headers = {"Foundry-Features": "HostedAgents=V1Preview"}

        if "orchestrator" in existing_agents:
            logger.info("Updating existing orchestrator agent")
            await project_client.agents.create_version(
                agent_name="orchestrator",
                definition=orchestrator_definition,
                description="Orchestrator agent that coordinates the execution of other agents",
                headers=hosted_headers,
            )
        else:
            logger.info("Creating new orchestrator agent")
            new_orch = await project_client.agents.create(
                name="orchestrator",
                definition=orchestrator_definition,
                description="Orchestrator agent that coordinates the execution of other agents",
                headers=hosted_headers,
            )
            existing_agents["orchestrator"] = new_orch

        # Start the orchestrator container
        await start_agent_container(project_endpoint)

        logger.info("Successfully imported agents into Azure AI Project")


async def start_agent_container(
    project_endpoint: str,
    agent_name: str = "orchestrator",
    agent_version: str = "1",
) -> dict:
    """
    Start a hosted agent container by calling the Azure AI Foundry REST API.

    Args:
        project_endpoint: The project endpoint URL.
        agent_name: The name of the agent to start (default: "orchestrator").
        agent_version: The version of the agent to start (default: "1").

    Returns:
        dict: The response from the API containing container status.
    """
    import aiohttp

    api_version = "2025-11-15-preview"

    # Construct the endpoint for starting the container
    endpoint = (
        f"{project_endpoint}"
        f"/agents/{agent_name}/versions/{agent_version}/containers/default:start"
        f"?api-version={api_version}"
    )

    logger.info(f"Starting agent container: {agent_name} v{agent_version}")

    async with AzureDeveloperCliCredential() as credential:
        token = await credential.get_token("https://ai.azure.com/.default")

        headers = {
            "Authorization": f"Bearer {token.token}",
            "Content-Type": "application/json",
            "Foundry-Features": "HostedAgents=V1Preview",
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(endpoint, headers=headers, json={}) as response:
                response_text = await response.text()

                if response.status in (200, 202):
                    logger.info(f"Agent container started successfully: {agent_name}")
                    try:
                        return await response.json()
                    except Exception:
                        return {"status": "started", "raw_response": response_text}
                elif response.status == 409:
                    logger.info(f"Agent container already running: {agent_name}")
                    return {"status": "already_running", "raw_response": response_text}
                else:
                    logger.error(
                        f"Failed to start agent container: {response.status} - {response_text}"
                    )
                    raise RuntimeError(
                        f"Failed to start agent container: {response.status} - {response_text}"
                    )


if __name__ == "__main__":
    import asyncio

    asyncio.run(deploy_agents())
