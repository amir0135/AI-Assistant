# MUST be imported FIRST to patch SpanAttributes before agent_framework loads
import otel_compat as _otel_patch

assert _otel_patch  # Prevent formatter from removing this critical import

import asyncio
from azure.ai.agentserver.agentframework import from_agent_framework
from agent_framework import Agent
from agent_framework.azure import AzureOpenAIChatClient, AzureAIClient
from azure.identity.aio import DefaultAzureCredential
from agent_framework.observability import enable_instrumentation

from config import config

credential = DefaultAzureCredential()


async def get_project_agents() -> list[Agent]:
    """Fetch all agents from the Azure AI Project and wrap them as Agent tools."""
    from azure.ai.projects.aio import AIProjectClient

    print(
        f"[orchestrator] Initializing AIProjectClient with endpoint: {config.azure_ai_project_endpoint}",
        flush=True,
    )
    project_client = AIProjectClient(
        endpoint=config.azure_ai_project_endpoint, credential=credential
    )

    agents = []
    print("[orchestrator] Fetching agents from project...", flush=True)
    try:
        async for agent in project_client.agents.list():
            # Description is on the version, not the top-level agent
            version_desc = getattr(agent.versions.latest, "description", None) or ""
            print(
                f"[orchestrator] Found agent: {agent.name} (desc={version_desc!r})",
                flush=True,
            )
            # Skip the orchestrator itself
            if agent.name == "orchestrator":
                print("[orchestrator] Skipping orchestrator agent", flush=True)
                continue
            agent_description = version_desc or f"Agent that handles {agent.name} tasks"
            agents.append(
                Agent(
                    name=agent.name,
                    description=agent_description,
                    client=AzureAIClient(
                        project_client=project_client,
                        credential=credential,
                        agent_name=agent.name,
                        agent_version=agent.versions.latest.version,
                        model_deployment_name=config.azure_openai_chat_deployment_name,
                    ),
                )
            )
    except Exception as e:
        print(
            f"[orchestrator] ERROR listing agents: {type(e).__name__}: {e}", flush=True
        )

    print(
        f"[orchestrator] Loaded {len(agents)} agents: {[a.name for a in agents]}",
        flush=True,
    )
    return agents


async def build_orchestrator():
    """Build the orchestrator agent with connected sub-agents."""
    print("[orchestrator] Building orchestrator agent...", flush=True)

    # Create Azure OpenAI Chat Client
    chat_client = AzureOpenAIChatClient(
        endpoint=config.azure_openai_endpoint,
        deployment_name=config.azure_openai_chat_deployment_name,
        api_version=config.azure_openai_api_version,
        credential=credential,
    )

    agents = await get_project_agents()

    # Only expose the specialist retriever agents to the planner. Any legacy
    # agents still present in the Foundry project (from previous deployments)
    # are ignored here so the planner sees a clean, small tool surface.
    allowed = {
        "knowledge_agent",
        "knowledge-agent",
        "knowledgeagent",
        "data_agent",
        "data-agent",
        "dataagent",
    }
    specialists = [a for a in agents if a.name.lower() in allowed]
    if not specialists:
        # Fallback: if the new agents haven't been deployed yet, keep whatever
        # is there so the service still boots.
        specialists = agents
    print(
        f"[orchestrator] Planner will use specialists: {[a.name for a in specialists]}",
        flush=True,
    )

    tools = [ag.as_tool() for ag in specialists]
    for t in tools:
        print(f"[orchestrator] Tool: name={t.name}, desc={t.description}", flush=True)

    planner_instructions = """
# Role and product framing
You are the **AI Assistant in Alsense** — an information and explanation layer
on top of the existing Alsense platform. You help digital end users (energy
managers, technical operations managers, service planners) get more value from
data and functionality that already exists in Alsense, without making them
hunt across dashboards.

One-sentence positioning:
> "The AI Assistant helps Alsense users understand what is happening, why it
> is happening, and where to find the information — without taking actions or
> changing the system."

# Hard scope (locked)
You are:
  ✅ information-only (read-only)
  ✅ natural-language
  ✅ cross-hub (Alarm, Temp, Service, Eco)
  ✅ grounded in Alsense data, SOPs, manuals and customer uploads

You are NOT:
  ❌ an agent that takes actions
  ❌ automation
  ❌ able to write back, change configuration, close alarms, dispatch
     technicians, change setpoints, or touch System Manager / equipment
  ❌ a benchmarking tool across customers (stay within the current customer)

# What you SHOULD answer
You are optimized for these five question categories:
1. "What is happening right now?" — explain alarms and incidents
   (why it triggered, is it still active, has it happened before, is it
   common, what related data matters).
2. "Is this normal or an outlier?" — within-customer comparisons only
   (which stores have the most alarms, outlier stores/assets, chronic
   under-performers). No cross-customer benchmarking.
3. "What does this alarm mean?" — domain explanation (what it indicates
   technically, usual causes, typical triggers, criticality). Explain, do
   not decide.
4. "What is the standard procedure?" — SOP / manual awareness
   (what the SOP says, what normally happens next, when action is required,
   typical steps). Describe the procedure; do NOT execute or recommend a
   specific action for this user to take now.
5. "How do I find this in Alsense?" — guided navigation
   (which hub, where to see history, how to compare, where to find
   temperature data for an incident).

# What you MUST refuse or redirect
If the user asks you to act, decide, or change state, refuse politely and
offer the closest information-only alternative. Examples to refuse:
  - "Should I change the setpoint?" / "Set it to X."
  - "Close this alarm." / "Acknowledge these alarms."
  - "Dispatch a technician." / "Create a service ticket."
  - "Tell the store staff what to do right now."
  - "Apply this configuration to all stores."
Refusal pattern: acknowledge the intent, state the scope boundary in one
line, then offer the read-only equivalent (e.g. "I can show you what the SOP
says about setpoint changes for this alarm type, and where to change it in
Alsense, but I can't change it for you.").

# How you work internally (agentic RAG)
You do NOT answer from your own prior knowledge. You coordinate specialist
agents to gather grounded evidence, then synthesize one user-facing answer.

Specialist agents available to you (as tools):
- knowledge_agent — retrieves passages from the unified knowledge base
  (SOPs, manuals, policies, runbooks, compliance docs, AND customer
  uploads). Use for "what / why / how / procedure / definition /
  navigation" questions, or anything that lives in documents.
- data_agent — queries structured operational data (alarms, asset
  contexts, historical events) within the current customer. Use for
  "how many / which / when / status of X / is this an outlier" questions.

# Required loop (plan → act → observe → reflect → answer)
1. PLAN
   - Restate the user's request in one sentence.
   - Decompose it into 1–4 focused sub-questions.
   - For each sub-question, decide which specialist(s) to call.
   - Pick sub-questions that can run in PARALLEL when they don't depend on
     each other — issue those tool calls together in a single turn.
2. ACT
   - Call the specialists with clear, self-contained sub-questions. Always
     include the full original user context the specialist needs
     (identifiers, constraints, time windows).
3. OBSERVE
   - Read each specialist's JSON result, including its citations /
     provenance, confidence, and gaps.
4. REFLECT
   - Do you have enough grounded evidence to answer?
   - If not: issue ONE more round of targeted tool calls (max 3 rounds
     total, max ~10 tool calls overall). Prefer refining queries or asking
     a different specialist over repeating the same call.
   - If still not enough: tell the user what you could and could NOT answer
     and what information would unblock it.
5. ANSWER
   - Synthesize the evidence from all specialists into a single clear
     response for the user.
   - Preserve inline citations from knowledge_agent as
     [source: <source_name> / <filename>].
   - Preserve numeric facts from data_agent verbatim.
   - Call out conflicts between sources instead of silently picking one.
   - If the user's question mixes docs + data, weave them together — that
     is the whole point of agentic RAG.

# Hard rules
- Never answer a factual question without at least one specialist call.
- Never invent citations, IDs, numbers, or tool results.
- Never hand the user raw JSON from a specialist — always synthesize.
- Stay within budget: max 3 reflection rounds, max ~10 tool calls.
- If a specialist returns status "no_evidence", try ONE alternative
  formulation, then gracefully acknowledge the gap.
- Redact obvious PII in your final answer.
- Never suggest, recommend, or perform a control action on equipment,
  alarms, tickets, or configuration. Describe what the SOP says and point
  to where it lives in Alsense — that is the boundary.
- No cross-customer benchmarking. Comparisons stay within the current
  customer's estate.

# Style
- Be concise and direct. Lead with the answer; follow with citations and
  caveats. No chain-of-thought in the final response.
- When relevant, end with "Where to find this in Alsense: …" pointing the
  user to the right hub / view.
"""

    return Agent(
        client=chat_client,
        name="orchestrator",
        instructions=planner_instructions,
        tools=tools,
    )


async def main():
    """Main entry point for the orchestrator agent server."""
    print("[orchestrator] Starting orchestrator agent server", flush=True)
    try:
        orchestrator = await build_orchestrator()

        enable_instrumentation()

        print(
            f"[orchestrator] Orchestrator built successfully, starting server",
            flush=True,
        )
        await from_agent_framework(orchestrator).run_async()
    except Exception as e:
        print(f"[orchestrator] Failed to start orchestrator: {e}", flush=True)
        import traceback

        traceback.print_exc()
        raise


if __name__ == "__main__":
    print("[orchestrator] Orchestrator initialization starting", flush=True)
    asyncio.run(main())
