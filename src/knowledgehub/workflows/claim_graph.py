import sqlite3
import time
import uuid
from pathlib import Path
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from src.knowledgehub.workflows import nodes
from src.knowledgehub.workflows.routing import route_after_load
from src.knowledgehub.workflows.state import ClaimState


FOLDER = Path(__file__).resolve().parents[3] / "storage" / "checkpoints"
FOLDER.mkdir(parents=True, exist_ok=True)


def traced(fn):
    def wrapper(state):
        start = time.time()
        update = fn(state)
        entry = {"node": fn.__name__, "status": "error" if update.get("errors") else "ok",
                 "seconds": round(time.time() - start, 3), "updated": list(update)}
        return {**update, "trace": [entry]}
    return wrapper


builder = StateGraph(ClaimState)
for fn in [nodes.load_claim, nodes.check_policy, nodes.retrieve_evidence,
           nodes.calculate_estimate, nodes.prepare_assessment, nodes.route_assessment]:
    builder.add_node(fn.__name__, traced(fn))


builder.add_edge(START, "load_claim")
builder.add_conditional_edges("load_claim", route_after_load, {"continue": "check_policy", "stop": END})
builder.add_conditional_edges("check_policy", route_after_load, {"continue": "retrieve_evidence", "stop": END})
builder.add_conditional_edges("retrieve_evidence", route_after_load, {"continue": "calculate_estimate", "stop": END})
builder.add_conditional_edges("calculate_estimate", route_after_load, {"continue": "prepare_assessment", "stop": END})
builder.add_edge("prepare_assessment", "route_assessment")
builder.add_edge("route_assessment", END)


checkpointer = SqliteSaver(sqlite3.connect(FOLDER / "claims.db", check_same_thread=False))
graph = builder.compile(checkpointer=checkpointer)


def run_assessment(claim_id, role, max_steps=10):
    thread_id = f"{claim_id}-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": max_steps}
    start = {"claim_id": claim_id, "role": role, "retrieved_evidence": [], "missing_information": [],
             "errors": [], "status": "started", "trace": []}
    return graph.invoke(start, config), thread_id
