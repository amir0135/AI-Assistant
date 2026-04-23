# AI Assistant

An AI-powered multi-agentic assistant built on Azure Container Apps and AI Foundry.

## Getting started

This repo uses [`Azure Developer CLI`](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/) to setup the solution.

To get started, make sure you have the Azure Developer CLI installed. Then, run the following command to set up the project:

> [!NOTE]
> It is recommended to leverage Python Virtual Environments:
>
> ```bash
> # Create venv
> python -m venv .venv
>
> # Ensure you're running under .venv
> source .venv/bin/activate # On Windows use `.venv\Scripts\activate`
> ```

```bash
# Once venv is ready
azd up
```

This command will provision the necessary Azure resources and deploy the application, including importing all generated agents
in AI Foundry.

You are free to make changes and deploy as many time as you want to refine this generated project.

> [!TIP]
> Make sure you run `git init` to activate the Git repository and track changes with commits

> [!TIP]
> You can run `azd deploy` to simply deploy the API tools - this will also update the agents definition in Foundry

> [!NOTE]
> This is a code-first approach: if you make changed directly in Foundry Playground **those will NOT be sync'ed back in the code and will be overwritten by later deployments**.

## Running evaluations

> [!NOTE]
> Make sure the Application Insights resource is connected to AI Foundry project. Simply navigate to the `Tracing` blade to check.

By default, the solution will be deployed "empty", without any specific data filled in.

You can run AI evaluations for the whole process by executing:

```bash
python infra/scripts/run_evals.py
```

This will take all generated `inputs` and ask the agentic team to process them. Once done, will see
the telemetry data in `Tracing` blade and the evaluation results under `Evaluation` in the Foundry portal.

## Using the bot from any application

The bot is exposed as a plain HTTP API on the orchestrator Container App — no Teams or Bot Framework channel required. Any application (web app, mobile app, CLI, another service) can call it:

```bash
curl -X POST "$ORCHESTRATOR_URL/responses" \
  -H "Content-Type: application/json" \
  -d '{"input":[{"type":"message","role":"user","content":[{"type":"input_text","text":"your prompt here"}]}]}'
```

`$ORCHESTRATOR_URL` is printed as an azd output (`ORCHESTRATOR_URL`). A reference `webchat` Container App is deployed alongside it as an embeddable browser UI — point it at the orchestrator or reuse the same `/responses` contract from your own frontend.

## Customer knowledge uploads

Customers can add their own knowledge files at runtime via the tools Container App:

```bash
# Upload one or more files
curl -X POST -F "files=@runbook.pdf" -F "files=@contacts.md" "$TOOLS_URL/upload"

# List uploaded files
curl "$TOOLS_URL/upload/list"

# Remove a file
curl -X DELETE "$TOOLS_URL/upload/filename.md"
```

Uploads land in the `customer-uploads` source of the same Azure AI Search knowledge base the agents already query, so customer content is immediately available alongside curated docs.

## Architecture

- An `Azure Container App` hosts all the agents' tools as OpenAPIs plus the `/upload` knowledge endpoints
- Another `Azure Container App` hosts the orchestrator with a generic `/responses` HTTP API that any application can call
- An optional `webchat` `Azure Container App` provides a reference browser UI that calls the orchestrator
- An `Azure AI Foundry` resource with `gpt-4.1`, `o4-mini`, and `text-embedding-3-large` deployments and a basic `Project` hosting the 6 agents
- An `Azure AI Search` knowledge base (MCP) with curated sources plus a runtime `customer-uploads` source, backed by an `Azure Storage` blob container
- An `Application Insights` resource collects traces
- A `User-assigned Managed Identity` guarantees keyless authentication

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
