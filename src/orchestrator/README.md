# Orchestrator Agent

This is the orchestrator agent that coordinates the execution of other agents in the process.

## Overview

The orchestrator uses the Microsoft Agent Framework to:

1. Load all agents from the Azure AI Project
2. Expose them as tools for the orchestrator
3. Coordinate execution based on user requests

## Local Development

```bash
# Install dependencies
uv sync --prerelease=allow

# Set environment variables
export AZURE_OPENAI_ENDPOINT="https://..."
export AZURE_OPENAI_CHAT_DEPLOYMENT_NAME="gpt-4.1"
export AZURE_OPENAI_API_VERSION="2024-02-15-preview"
export AZURE_AI_PROJECT_ENDPOINT="https://..."

# Run the orchestrator
python main.py
```

## Deployment

The orchestrator is deployed as a container app and registered as an `ImageBasedHostedAgentDefinition` in Azure AI Foundry.
