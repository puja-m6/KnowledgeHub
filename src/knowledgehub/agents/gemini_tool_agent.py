import json
import time
from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage
from langchain_core.output_parsers import StrOutputParser
from src.knowledgehub.rag.chain import llm
from src.knowledgehub.reliability.retry import TIMEOUTS, safe_call
from src.knowledgehub.tools.claims import get_claim_details
from src.knowledgehub.tools.policy import lookup_policy_coverage
from src.knowledgehub.tools.estimates import calculate_repair_estimate
from src.knowledgehub.tools.knowledge import search_knowledge


SYSTEM = ("You are a motor-claims assistant. Use the tools for claim facts, coverage and estimates. "
          "Never invent claim data. If a tool returns an error, say so. "
          "Label every assessment as preliminary; a human reviewer makes the final decision.")

UNAVAILABLE = "The assistant is temporarily unavailable, so no answer was generated. Please try again."


@tool("get_claim_details")
def claim_tool(claim_id: str) -> dict:
    """Get a claim's status and details. Call this first whenever the user mentions a claim ID such as CLM-1004."""
    return get_claim_details(claim_id)


@tool("lookup_policy_coverage")
def policy_tool(policy_number: str, incident_date: str, damage_type: str) -> dict:
    """Check coverage for a claim. Call this after get_claim_details, using the policy number, incident date (YYYY-MM-DD) and damage type it returned."""
    return lookup_policy_coverage(policy_number, incident_date, damage_type)


@tool("calculate_repair_estimate")
def estimate_tool(damage_type: str, vehicle_type: str, severity: str) -> dict:
    """Calculate an indicative repair estimate. Call this when the user asks for a repair cost, using the claim's damage type, vehicle type and severity."""
    return calculate_repair_estimate(damage_type, vehicle_type, severity)


def make_tools(role):
    @tool("search_knowledge")
    def search_tool(question: str) -> dict:
        """Search policy, SOP and historical-claim documents. Call this for questions about what a policy or procedure says."""
        return search_knowledge(question, role)

    return [claim_tool, policy_tool, estimate_tool, search_tool]


def run_tool(tools, call, trace):
    start = time.time()
    try:
        if call["name"] not in tools:
            result = {"ok": False, "error_code": "UNKNOWN_TOOL", "message": f"No tool named {call['name']}"}
        else:
            result = tools[call["name"]].invoke(call["args"])
    except Exception:
        result = {"ok": False, "error_code": "BAD_ARGUMENTS", "message": "Tool arguments were malformed"}
    trace.append({"tool": call["name"], "args": call["args"], "ok": result["ok"],
                  "error_code": result.get("error_code"), "seconds": round(time.time() - start, 3),
                  "result": result})
    return result


def ask_agent(question, role="claims_officer", model=None, max_steps=5):
    tools = {t.name: t for t in make_tools(role)}
    model = model or llm.bind_tools(list(tools.values()))
    messages = [SystemMessage(SYSTEM), HumanMessage(question)]
    trace = []
    for _ in range(max_steps):
        reply = safe_call("gemini_agent", "agent", model.invoke, messages, timeout=TIMEOUTS["gemini"])
        if isinstance(reply, dict):   # Gemini failed after its retries
            return {"answer": UNAVAILABLE, "trace": trace, "generation_available": False,
                    "error_category": reply["error_category"]}
        messages.append(reply)
        if not reply.tool_calls:
            return {"answer": StrOutputParser().invoke(reply), "trace": trace}
        for call in reply.tool_calls:
            result = run_tool(tools, call, trace)
            messages.append(ToolMessage(json.dumps(result), tool_call_id=call["id"]))
    return {"answer": "Stopped: step limit reached.", "trace": trace}
