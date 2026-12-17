import uuid
import requests
import streamlit as st

API = "http://127.0.0.1:8000"
ROLES = ["claims_officer", "claims_reviewer"]
SOURCE_TYPES = ["policy", "sop", "historical_claim"]
EXAMPLES = [
    "Does third-party-only cover damage to the policyholder's own vehicle?",
    "What evidence is required for a front bumper claim?",
    "What must be checked before a surveyor is assigned?",
]

st.set_page_config(page_title="KnowledgeHub", layout="wide")
st.title("KnowledgeHub – Motor Claims Assistant")
st.caption("Decision support only. A human reviewer makes every claim decision.")

role = st.sidebar.selectbox("Role", ROLES)
session_id = st.sidebar.text_input("Session ID", "officer-1")
st.sidebar.caption("Follow-up questions use earlier questions from the same session ID. "
                   "Change the session ID to start a fresh conversation.")


def call(method, path, headers=None, **kwargs):
    """Calls the API. Shows an error and returns None if anything fails."""
    all_headers = {"X-Role": role, "X-Session-Id": session_id, **(headers or {})}
    try:
        r = requests.request(method, API + path, headers=all_headers, timeout=300, **kwargs)
    except requests.RequestException:
        st.error("Cannot reach the API. Start it with: py -m uvicorn src.knowledgehub.api.main:app")
        return None
    is_json = r.headers.get("content-type", "").startswith("application/json")
    if r.status_code >= 400:
        st.error(f"{r.status_code}: {r.json().get('detail') if is_json else r.text}")
        return None
    return r.json()


def show_report(out):
    c1, c2, c3 = st.columns(3)
    c1.metric("Status", out["status"])
    c2.metric("AI recommendation", out.get("preliminary_recommendation", "-"))
    estimate = out.get("estimate") or {}
    c3.metric("Indicative estimate", f"{estimate.get('currency', '')} {estimate.get('total', '-')}")
    if out.get("missing_information"):
        st.warning("Missing evidence: " + ", ".join(out["missing_information"]))
    for note in out.get("uncertainty", []):
        st.info(note)
    with st.expander("Full report"):
        st.json(out)
    st.write("**Workflow trace**")
    st.dataframe(out["trace"])


ask_tab, claim_tab, review_tab = st.tabs(["Ask", "Claim", "Review & Audit"])

with ask_tab:
    st.caption("Ask about policy wording, procedures or past cases. Examples: " + " | ".join(EXAMPLES))
    question = st.text_input("Question")
    c1, c2 = st.columns(2)
    sources = c1.multiselect("Source types (empty = all)", SOURCE_TYPES)
    top_k = c2.slider("Passages", 1, 10, 5)
    if st.button("Ask", disabled=not question):
        out = call("post", "/knowledge/query",
                   json={"question": question, "top_k": top_k, "source_types": sources or None})
        if out:
            if not out.get("generation_available", True):
                st.warning(out["message"])
            elif out["abstained"]:
                st.warning("The documents do not contain enough evidence to answer this question.")
            else:
                st.markdown(out["answer"])
                if out["citations"]:
                    st.write("**Citations**")
                    st.dataframe(out["citations"])
            st.caption(f"Search query used: {out['rewritten_query']}")
            with st.expander(f"Retrieved passages ({len(out['retrieved_chunks'])})"):
                for chunk in out["retrieved_chunks"]:
                    st.markdown(f"**{chunk['chunk_id']}**")
                    st.write(chunk["text"])

with claim_tab:
    claim_id = st.text_input("Claim ID", "CLM-1004")
    key_name = f"key-{claim_id}"
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("Open claim"):
        out = call("get", f"/claims/{claim_id}")
        if out:
            st.json(out)
    if c2.button("Preliminary assessment"):
        out = call("post", f"/claims/{claim_id}/preliminary-assessment")
        if out:
            show_report(out)
    if c3.button("Submit for review"):
        # The same key is reused until reset, so a double click cannot create a second review
        key = st.session_state.setdefault(key_name, str(uuid.uuid4()))
        out = call("post", f"/claims/{claim_id}/submit-for-review",
                   headers={"Idempotency-Key": key}, params={"session_id": session_id})
        if out:
            st.session_state["review_id"] = out["review_id"]
            st.session_state["case_id"] = claim_id
            label = "Existing review returned" if out["replayed"] else "Review request created"
            st.success(f"{label}: {out['review_id']}. Open the Review & Audit tab to decide.")
            st.write("**Policy specialist**")
            st.json(out["policy_findings"])
            st.write("**Evidence specialist**")
            st.json(out["evidence_findings"])
    if c4.button("New review request"):
        st.session_state.pop(key_name, None)
        st.info("The next submit will create a new review request.")

with review_tab:
    st.subheader("Reviewer decision")
    review_id = st.text_input("Review ID", st.session_state.get("review_id", ""))
    decision = st.radio("Decision", ["approve", "override", "request_more_information"], horizontal=True)
    reviewer_id = st.text_input("Reviewer ID", "rev-1")
    reason = st.text_input("Reason (required for override)")
    new_recommendation = st.selectbox("New recommendation (override only)", ["covered", "not_covered", "needs_review"])
    missing = st.text_input("Missing items, comma-separated (request more information only)")
    if st.button("Submit decision", disabled=not review_id):
        body = {"decision": decision, "reviewer_id": reviewer_id, "reason": reason or None,
                "new_recommendation": new_recommendation if decision == "override" else None,
                "missing_items": [m.strip() for m in missing.split(",") if m.strip()]}
        out = call("post", f"/reviews/{review_id}/decision", json=body)
        if out:
            st.session_state["case_id"] = out["claim_id"]
            st.success(f"Status: {out['status']}")
            st.write(f"Original AI recommendation (unchanged): **{out['ai_recommendation']}**")
            st.json(out["human_decision"])

    st.divider()
    st.subheader("Audit trail")
    case_id = st.text_input("Case (claim) ID", st.session_state.get("case_id", "CLM-1004"))
    if st.button("Show audit trail"):
        out = call("get", f"/cases/{case_id}/audit")
        if out:
            st.metric("Current status", out["current_status"])
            st.write("**Audit events**")
            st.dataframe(out["events"])
            st.write("**Tool calls**")
            st.dataframe(out["tool_calls"])
