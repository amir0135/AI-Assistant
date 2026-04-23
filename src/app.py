import os
import sys
from fastapi import FastAPI
import logging
import importlib.util
from fastapi import Request, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi_mcp import FastApiMCP

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

# Collect routers and their operation IDs for per-agent MCP mounting
loaded_routers: dict[str, list[str]] = {}


def load_routes_from_tools():
    """Load tool routers and mount per-agent MCP servers."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    tools_dir = os.path.join(base_dir, "tools")

    if not os.path.isdir(tools_dir):
        return

    for filename in os.listdir(tools_dir):
        if filename.endswith(".py"):
            file_path = os.path.join(tools_dir, filename)
            module_name = filename[:-3]
            spec = importlib.util.spec_from_file_location(module_name, file_path)

            assert spec is not None, f"Could not create module spec for {module_name}"
            module = importlib.util.module_from_spec(spec)
            # Register in sys.modules BEFORE executing so Pydantic / FastAPI
            # can resolve forward references to types defined in this module.
            sys.modules[module_name] = module

            assert spec.loader is not None, f"Loader for module {module_name} is None"
            try:
                spec.loader.exec_module(module)
            except Exception as e:
                logger.error(f"Error importing module '{module_name}': {e}")
                sys.modules.pop(module_name, None)
                continue

            if hasattr(module, "router"):
                router = module.router
                app.include_router(router)

                # Collect operation IDs from this router's routes
                operation_ids = []
                for route in router.routes:
                    if hasattr(route, "endpoint"):
                        op_id = (
                            getattr(route, "operation_id", None)
                            or route.endpoint.__name__
                        )
                        operation_ids.append(op_id)

                # Derive agent ID from router prefix (e.g., "/order_agent" -> "order_agent")
                prefix = getattr(router, "prefix", "").strip("/")
                if prefix:
                    loaded_routers[prefix] = operation_ids
                    logger.info(
                        f"Loaded router '{prefix}' with operations: {operation_ids}"
                    )


load_routes_from_tools()

# Mount a separate MCP server per agent router
for agent_prefix, operations in loaded_routers.items():
    mcp_server = FastApiMCP(
        app,
        name=f"{agent_prefix} Tools",
        include_operations=operations,
    )
    # Mount SSE transport (Foundry MCPTool tries GET {server_url}/sse as fallback)
    mcp_server.mount_sse(mount_path=f"/mcp/{agent_prefix}/sse")
    # Mount Streamable HTTP transport at the server_url base path
    mcp_server.mount_http(mount_path=f"/mcp/{agent_prefix}")
    logger.info(
        f"Mounted MCP server at /mcp/{agent_prefix} (HTTP+SSE) with {len(operations)} tools"
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=200,
        content={
            "success": False,
            "error": "Invalid input",
            "details": exc.errors(),
        },
    )


# Keep OpenAPI per-agent schema endpoint for backward compatibility
@app.get("/openapi/{router_prefix}", include_in_schema=False)
async def get_router_openapi(router_prefix: str, request: Request):
    full_schema = app.openapi()
    filtered_paths = {
        path: path_item
        for path, path_item in full_schema.get("paths", {}).items()
        if path.startswith(f"/{router_prefix}")
    }
    if not filtered_paths:
        raise HTTPException(
            status_code=404,
            detail="No endpoints found for the specified router prefix.",
        )
    filtered_schema = {
        "openapi": full_schema.get("openapi", ""),
        "info": full_schema.get("info", {}),
        "paths": filtered_paths,
        "components": full_schema.get("components", {}),
        "servers": full_schema.get(
            "servers",
            [{"url": f"{request.base_url.scheme}://{request.base_url.netloc}"}],
        ),
    }
    return JSONResponse(content=filtered_schema)


# ---------------------------------------------------------------------------
# Customer knowledge upload endpoint
# ---------------------------------------------------------------------------
# Configuration from environment variables
AZURE_STORAGE_ACCOUNT_NAME = os.environ.get("AZURE_STORAGE_ACCOUNT_NAME", "")
KNOWLEDGE_CONTAINER_NAME = os.environ.get("KNOWLEDGE_CONTAINER_NAME", "knowledge")
KB_NAME = os.environ.get("KB_NAME", "managed-services-alarm-triage-kb")
AZURE_SEARCH_ENDPOINT = os.environ.get("AZURE_SEARCH_ENDPOINT", "")
SEARCH_API_VERSION = os.environ.get("SEARCH_API_VERSION", "2025-11-01-preview")
CUSTOMER_UPLOADS_PREFIX = "customer-uploads"

# Source name convention used in deploy_agents.py
_kb_prefix = KB_NAME[:20] if len(KB_NAME) > 20 else KB_NAME
_CUSTOMER_SOURCE_NAME = f"{_kb_prefix}-{CUSTOMER_UPLOADS_PREFIX}-source"
_CUSTOMER_INDEXER_NAME = f"{_CUSTOMER_SOURCE_NAME}-indexer"

ALLOWED_EXTENSIONS = {
    # text / docs
    ".md",
    ".txt",
    ".pdf",
    ".docx",
    ".html",
    ".json",
    ".csv",
    # images (text is extracted via the indexer's OCR skill)
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".bmp",
    ".tiff",
    ".tif",
    ".webp",
}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB


@app.post("/upload")
async def upload_customer_knowledge(files: list[UploadFile] = File(...)):
    """Upload one or more knowledge files that customers want agents to consult.

    Files are stored in the blob container under the customer-uploads folder of
    the managed-services knowledge base and picked up by the Azure AI Search
    indexer. Returns the uploaded filenames and indexer status.
    """
    if not AZURE_STORAGE_ACCOUNT_NAME:
        raise HTTPException(
            status_code=500,
            detail="AZURE_STORAGE_ACCOUNT_NAME is not configured on the server.",
        )

    from azure.identity.aio import DefaultAzureCredential
    from azure.storage.blob.aio import BlobServiceClient

    uploaded: list[dict] = []
    credential = DefaultAzureCredential()
    try:
        blob_service = BlobServiceClient(
            account_url=f"https://{AZURE_STORAGE_ACCOUNT_NAME}.blob.core.windows.net",
            credential=credential,
        )
        try:
            container_client = blob_service.get_container_client(
                KNOWLEDGE_CONTAINER_NAME
            )
            for uf in files:
                filename = os.path.basename(uf.filename or "")
                if not filename:
                    continue
                ext = os.path.splitext(filename)[1].lower()
                if ext and ext not in ALLOWED_EXTENSIONS:
                    raise HTTPException(
                        status_code=400,
                        detail=f"File type '{ext}' is not allowed. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
                    )
                data = await uf.read()
                if len(data) > MAX_FILE_SIZE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File '{filename}' exceeds max size {MAX_FILE_SIZE_BYTES} bytes.",
                    )
                blob_path = f"{KB_NAME}/{CUSTOMER_UPLOADS_PREFIX}/{filename}"
                bc = container_client.get_blob_client(blob_path)
                await bc.upload_blob(data, overwrite=True)
                uploaded.append(
                    {
                        "filename": filename,
                        "blob_path": blob_path,
                        "size_bytes": len(data),
                    }
                )
                logger.info(
                    "Uploaded customer knowledge file: %s (%d bytes)",
                    blob_path,
                    len(data),
                )
        finally:
            await blob_service.close()

        # Trigger indexer run so files become searchable quickly
        indexer_status = await _trigger_customer_indexer(credential)
    finally:
        await credential.close()

    return JSONResponse(
        content={
            "success": True,
            "uploaded_files": uploaded,
            "indexer": indexer_status,
            "note": "Files are uploaded. It may take up to a few minutes for them to become searchable.",
        }
    )


async def _trigger_customer_indexer(credential) -> dict:
    """Call Azure AI Search run indexer API on the customer-uploads indexer."""
    if not AZURE_SEARCH_ENDPOINT:
        return {"triggered": False, "reason": "AZURE_SEARCH_ENDPOINT not configured"}
    try:
        import aiohttp

        token = await credential.get_token("https://search.azure.com/.default")
        url = (
            f"{AZURE_SEARCH_ENDPOINT}/indexers/{_CUSTOMER_INDEXER_NAME}/run"
            f"?api-version={SEARCH_API_VERSION}"
        )
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url,
                headers={"Authorization": f"Bearer {token.token}"},
            ) as resp:
                if resp.status in (200, 202, 204):
                    return {"triggered": True, "indexer": _CUSTOMER_INDEXER_NAME}
                body = await resp.text()
                return {
                    "triggered": False,
                    "indexer": _CUSTOMER_INDEXER_NAME,
                    "status": resp.status,
                    "detail": body[:500],
                }
    except Exception as exc:  # pragma: no cover - best-effort trigger
        logger.warning("Failed to trigger customer indexer: %s", exc)
        return {"triggered": False, "error": str(exc)}


@app.get("/upload/list")
async def list_customer_knowledge():
    """List files currently in the customer-uploads folder."""
    if not AZURE_STORAGE_ACCOUNT_NAME:
        raise HTTPException(status_code=500, detail="Storage not configured")

    from azure.identity.aio import DefaultAzureCredential
    from azure.storage.blob.aio import BlobServiceClient

    prefix = f"{KB_NAME}/{CUSTOMER_UPLOADS_PREFIX}/"
    items: list[dict] = []
    credential = DefaultAzureCredential()
    try:
        blob_service = BlobServiceClient(
            account_url=f"https://{AZURE_STORAGE_ACCOUNT_NAME}.blob.core.windows.net",
            credential=credential,
        )
        try:
            container_client = blob_service.get_container_client(
                KNOWLEDGE_CONTAINER_NAME
            )
            async for blob in container_client.list_blobs(name_starts_with=prefix):
                items.append(
                    {
                        "name": blob.name[len(prefix) :],
                        "size_bytes": blob.size,
                        "last_modified": (
                            blob.last_modified.isoformat()
                            if blob.last_modified
                            else None
                        ),
                    }
                )
        finally:
            await blob_service.close()
    finally:
        await credential.close()
    return {"files": items, "count": len(items)}


@app.delete("/upload/{filename}")
async def delete_customer_knowledge(filename: str):
    """Delete a previously uploaded customer knowledge file."""
    if not AZURE_STORAGE_ACCOUNT_NAME:
        raise HTTPException(status_code=500, detail="Storage not configured")

    # Prevent path traversal
    filename = os.path.basename(filename)
    if not filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    from azure.identity.aio import DefaultAzureCredential
    from azure.storage.blob.aio import BlobServiceClient

    credential = DefaultAzureCredential()
    try:
        blob_service = BlobServiceClient(
            account_url=f"https://{AZURE_STORAGE_ACCOUNT_NAME}.blob.core.windows.net",
            credential=credential,
        )
        try:
            container_client = blob_service.get_container_client(
                KNOWLEDGE_CONTAINER_NAME
            )
            blob_path = f"{KB_NAME}/{CUSTOMER_UPLOADS_PREFIX}/{filename}"
            bc = container_client.get_blob_client(blob_path)
            try:
                await bc.delete_blob()
            except Exception as exc:
                raise HTTPException(
                    status_code=404, detail=f"File not found: {filename}"
                ) from exc
        finally:
            await blob_service.close()

        indexer_status = await _trigger_customer_indexer(credential)
    finally:
        await credential.close()
    return {"success": True, "deleted": filename, "indexer": indexer_status}
