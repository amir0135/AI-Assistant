"""Generate an animated GIF that walks through the current agentic-RAG pipeline.

User → Planner (orchestrator) → {KnowledgeAgent | DataAgent} → Synthesized answer
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.patches as patches
import matplotlib.pyplot as plt
from matplotlib.animation import PillowWriter, FuncAnimation

OUT = Path(__file__).resolve().parents[1] / "docs" / "agents-pipeline.gif"
OUT.parent.mkdir(parents=True, exist_ok=True)

USER = "user"
PLANNER = "planner"
KA = "knowledge"
DA = "data"
KB = "kb"
TOOLS = "tools"
ANSWER = "answer"

STEPS = [
    {
        "title": "1. User asks a question",
        "subtitle": "Alsense chat UI",
        "desc": (
            "Digital end user (energy / ops manager) asks in natural\n"
            "language. They can also attach images or knowledge files\n"
            "that get indexed into customer-uploads."
        ),
        "active": {USER},
        "edges": [(USER, PLANNER)],
    },
    {
        "title": "2. Planner decomposes",
        "subtitle": "orchestrator agent (read-only)",
        "desc": (
            "Planner restates the request and splits it into focused\n"
            "sub-questions, routed to the right specialist in parallel.\n"
            "Never answers from its own knowledge. Refuses action asks."
        ),
        "active": {PLANNER},
        "edges": [(USER, PLANNER)],
    },
    {
        "title": "3a. KnowledgeAgent retrieves",
        "subtitle": "docs, SOPs, manuals, customer uploads",
        "desc": (
            "Runs hybrid search over the unified KB (curated docs +\n"
            "customer uploads) and returns grounded passages with\n"
            "[source: ...] citations. No prior knowledge, no guessing."
        ),
        "active": {PLANNER, KA, KB},
        "edges": [(PLANNER, KA), (KA, KB)],
    },
    {
        "title": "3b. DataAgent queries operational data",
        "subtitle": "alarms / assets / history (within customer)",
        "desc": (
            "Calls read-only tools via MCP - list_alarms,\n"
            "get_alarm_context, get_asset_history - and returns compact\n"
            "records with provenance. Numbers and timestamps verbatim."
        ),
        "active": {PLANNER, DA, TOOLS},
        "edges": [(PLANNER, DA), (DA, TOOLS)],
    },
    {
        "title": "4. Planner reflects",
        "subtitle": "plan -> act -> observe -> reflect",
        "desc": (
            "Reads each specialist's JSON, checks citations and gaps.\n"
            "If evidence is thin, issues one more targeted round (max 3\n"
            "rounds, ~10 tool calls). Otherwise proceeds to synthesis."
        ),
        "active": {PLANNER, KA, DA},
        "edges": [(KA, PLANNER), (DA, PLANNER)],
    },
    {
        "title": "5. Grounded answer",
        "subtitle": "cited + 'Where to find this in Alsense'",
        "desc": (
            "One synthesized response: KB facts with inline citations,\n"
            "DataAgent numbers preserved verbatim, conflicts surfaced,\n"
            "and a pointer to the right Alsense hub. No actions taken."
        ),
        "active": {PLANNER, ANSWER},
        "edges": [(PLANNER, ANSWER)],
    },
]

W, H = 16, 9.2

NODES: dict[str, dict] = {
    USER: {
        "x": 0.6,
        "y": 5.4,
        "w": 2.2,
        "h": 1.1,
        "title": "User",
        "sub": "Alsense chat UI",
        "color": "#4C8BF5",
    },
    PLANNER: {
        "x": 5.0,
        "y": 5.3,
        "w": 3.0,
        "h": 1.3,
        "title": "Planner",
        "sub": "orchestrator (read-only)",
        "color": "#F2A33A",
    },
    KA: {
        "x": 10.0,
        "y": 6.6,
        "w": 3.0,
        "h": 1.1,
        "title": "KnowledgeAgent",
        "sub": "docs + SOPs + uploads",
        "color": "#2FA36B",
    },
    DA: {
        "x": 10.0,
        "y": 4.8,
        "w": 3.0,
        "h": 1.1,
        "title": "DataAgent",
        "sub": "alarms / assets / history",
        "color": "#E0558A",
    },
    KB: {
        "x": 13.5,
        "y": 6.6,
        "w": 2.1,
        "h": 1.1,
        "title": "KB",
        "sub": "AI Search (hybrid)",
        "color": "#2FA36B",
    },
    TOOLS: {
        "x": 13.5,
        "y": 4.8,
        "w": 2.1,
        "h": 1.1,
        "title": "Tools (MCP)",
        "sub": "FastAPI routes",
        "color": "#E0558A",
    },
    ANSWER: {
        "x": 5.0,
        "y": 3.2,
        "w": 3.0,
        "h": 1.2,
        "title": "Cited answer",
        "sub": "+ Alsense navigation pointer",
        "color": "#8E6FD6",
    },
}

fig, ax = plt.subplots(figsize=(W, H), dpi=130)
fig.patch.set_facecolor("#0F1115")
ax.set_facecolor("#0F1115")
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.set_axis_off()

ax.text(
    W / 2,
    H - 0.4,
    "AI Assistant in Alsense - Agentic-RAG Pipeline",
    ha="center",
    va="center",
    color="white",
    fontsize=17,
    fontweight="bold",
)
ax.text(
    W / 2,
    H - 0.85,
    "Read-only information layer. Planner fans out to KnowledgeAgent + DataAgent, synthesizes a cited answer.",
    ha="center",
    va="center",
    color="#AAB2BD",
    fontsize=10,
)

node_patches: dict[str, patches.FancyBboxPatch] = {}
node_titles: dict[str, plt.Text] = {}
node_subs: dict[str, plt.Text] = {}
for nid, n in NODES.items():
    p = patches.FancyBboxPatch(
        (n["x"], n["y"]),
        n["w"],
        n["h"],
        boxstyle="round,pad=0.04,rounding_size=0.12",
        linewidth=1.5,
        edgecolor="#3A3F4B",
        facecolor="#1C2029",
    )
    ax.add_patch(p)
    node_patches[nid] = p
    node_titles[nid] = ax.text(
        n["x"] + n["w"] / 2,
        n["y"] + n["h"] - 0.33,
        n["title"],
        ha="center",
        va="center",
        color="white",
        fontsize=11,
        fontweight="bold",
    )
    node_subs[nid] = ax.text(
        n["x"] + n["w"] / 2,
        n["y"] + 0.3,
        n["sub"],
        ha="center",
        va="center",
        color="#AAB2BD",
        fontsize=8.5,
    )

ALL_EDGES = [
    (USER, PLANNER, 0.0),
    (PLANNER, KA, 0.15),
    (PLANNER, DA, -0.15),
    (KA, KB, 0.0),
    (DA, TOOLS, 0.0),
    (KA, PLANNER, -0.3),
    (DA, PLANNER, 0.3),
    (PLANNER, ANSWER, 0.0),
]

edge_arrows: dict[tuple[str, str], patches.FancyArrowPatch] = {}
for src, dst, curv in ALL_EDGES:
    s, d = NODES[src], NODES[dst]
    sx, sy = s["x"] + s["w"] / 2, s["y"] + s["h"] / 2
    dx, dy = d["x"] + d["w"] / 2, d["y"] + d["h"] / 2
    arr = patches.FancyArrowPatch(
        (sx, sy),
        (dx, dy),
        arrowstyle="->",
        connectionstyle=f"arc3,rad={curv}",
        mutation_scale=14,
        linewidth=1.3,
        color="#2A2F3A",
        shrinkA=30,
        shrinkB=30,
    )
    ax.add_patch(arr)
    edge_arrows[(src, dst)] = arr

panel = patches.FancyBboxPatch(
    (0.5, 0.4),
    W - 1.0,
    2.6,
    boxstyle="round,pad=0.05,rounding_size=0.12",
    linewidth=1.5,
    edgecolor="#3A3F4B",
    facecolor="#151922",
)
ax.add_patch(panel)

step_title = ax.text(
    0.9, 2.55, "", ha="left", va="center", color="white", fontsize=14, fontweight="bold"
)
step_sub = ax.text(
    0.9,
    2.15,
    "",
    ha="left",
    va="center",
    color="#F2A33A",
    fontsize=11,
    fontstyle="italic",
)
step_desc = ax.text(
    0.9,
    1.15,
    "",
    ha="left",
    va="center",
    color="#E4E6EB",
    fontsize=11,
    linespacing=1.55,
)
step_counter = ax.text(
    W - 0.8, 2.55, "", ha="right", va="center", color="#6C7A89", fontsize=10
)


def apply_step(idx: int) -> None:
    step = STEPS[idx]
    active = step["active"]
    active_edges = {(s, d) for s, d in step["edges"]}

    for nid, p in node_patches.items():
        if nid in active:
            color = NODES[nid]["color"]
            p.set_edgecolor(color)
            p.set_facecolor(color)
            p.set_linewidth(2.6)
            node_titles[nid].set_color("white")
            node_subs[nid].set_color("white")
        else:
            p.set_edgecolor("#3A3F4B")
            p.set_facecolor("#1C2029")
            p.set_linewidth(1.5)
            node_titles[nid].set_color("#E4E6EB")
            node_subs[nid].set_color("#AAB2BD")

    for key, arr in edge_arrows.items():
        if key in active_edges:
            arr.set_color(NODES[key[0]]["color"])
            arr.set_linewidth(2.4)
        else:
            arr.set_color("#2A2F3A")
            arr.set_linewidth(1.3)

    step_title.set_text(step["title"])
    step_sub.set_text(step["subtitle"])
    step_sub.set_color(NODES[next(iter(active))]["color"])
    step_desc.set_text(step["desc"])
    step_counter.set_text(f"step {idx + 1} / {len(STEPS)}")


FRAMES_PER_STEP = 5
total_frames = len(STEPS) * FRAMES_PER_STEP


def frame_update(frame: int):
    apply_step(frame // FRAMES_PER_STEP)
    return []


anim = FuncAnimation(fig, frame_update, frames=total_frames, interval=500, blit=False)
writer = PillowWriter(fps=2)
anim.save(OUT, writer=writer, dpi=130)
print(f"Wrote {OUT}")
