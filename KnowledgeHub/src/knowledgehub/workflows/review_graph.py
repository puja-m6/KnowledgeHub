import sqlite3
import uuid
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from src.knowledgehub.workflows import nodes, specialists, review
from src.knowledgehub.workflows.claim_graph import traced, FOLDER
from src.knowledgehub.workflows.routing import route_after_load
from src.knowledgehub.workflows.state import ReviewState

WORKERS = ["policy_specialist", "evidence_specialist", "assessment_coordinator"]

builder = StateGraph(ReviewState)
for fn in [nodes.load_claim, nodes.check_policy, nodes.retrieve_evidence, nodes.calculate_estimate,
           specialists.supervisor, specialists.policy_specialist, specialists.evidence_specialist,
           specialists.assessment_coordinator, review.create_review_request, review.human_review]:
    builder.add_node(fn.__name__, traced(fn))

builder.add_edge(START, "load_claim")
builder.add_conditional_edges("load_claim", route_after_load, {"continue": "check_policy", "stop": END})
builder.add_conditional_edges("check_policy", route_after_load, {"continue": "retrieve_evidence", "stop": END})
builder.add_conditional_edges("retrieve_evidence", route_after_load, {"continue": "calculate_estimate", "stop": END})
builder.add_conditional_edges("calculate_estimate", route_after_load, {"continue": "supervisor", "stop": END})
builder.add_conditional_edges("supervisor", lambda s: s["next_worker"], {w: w for w in WORKERS})
builder.add_edge("policy_specialist", "supervisor")
builder.add_edge("evidence_specialist", "supervisor")
builder.add_edge("assessment_coordinator", "create_review_request")
builder.add_edge("create_review_request", "human_review")
builder.add_edge("human_review", END)

checkpointer = SqliteSaver(sqlite3.connect(FOLDER / "reviews.db", check_same_thread=False))
graph = builder.compile(checkpointer=checkpointer)


def start_review(claim_id, role, max_steps=25):
    thread_id = f"{claim_id}-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": max_steps}
    start = {"claim_id": claim_id, "role": role, "thread_id": thread_id, "retrieved_evidence": [],
             "missing_information": [], "errors": [], "status": "started", "trace": [],
             "policy_findings": None, "evidence_findings": None, "next_worker": "",
             "review_id": "", "human_decision": None}
    graph.invoke(start, config)
    return graph.get_state(config).values, thread_id


def get_review_state(thread_id):
    return graph.get_state({"configurable": {"thread_id": thread_id}}).values


def resume_review(thread_id, decision):
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    graph.invoke(Command(resume=decision), config)
    return graph.get_state(config).values
