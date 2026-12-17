# KnowledgeHub — Day 32: Document Ingestion and Persistent ChromaDB

KnowledgeHub is a decision-support assistant for claims officers at the fictional insurer Northstar Assurance.
Day 32 loads policy wording, SOPs and historical case summaries, validates their metadata, chunks them,
and stores them in a persistent ChromaDB collection. All data is synthetic.

## Setup (Conda)
    conda activate <your-env-name>
    pip install -r requirements.txt
    cp .env.example .env          # add GOOGLE_API_KEY (never commit .env)

## Folder structure (Day 32)
    KnowledgeHub/
    ├── data/
    │   ├── raw/{policies,sops,historical_claims}/   # 19 PDFs (+ TXT mirrors, not loaded)
    │   └── metadata/document_metadata.json          # metadata manifest
    ├── storage/chroma_db/                            # gitignored  <!-- CHECK path -->
    ├── notebooks/
    │   ├── 01_document_loading.ipynb                 <!-- CHECK name -->
    │   └── 02_chunking_experiments.ipynb             <!-- CHECK name -->
    ├── src/ingestion/
    │   ├── loaders.py      # load_documents(), normalise_documents()
    │   ├── metadata.py     # required-metadata validation
    │   ├── chunking.py     # chunk_documents()
    │   └── indexer.py      # index_documents(), reindex_document(), vectorstore
    └── tests/
        ├── unit/test_chunking.py
        └── integration/test_chroma_retrieval.py

## Data flow
PDF files → `load_documents()` (reads the manifest, rejects bad files) → `normalise_documents()`
→ `chunk_documents()` → `index_documents()` (Gemini embeddings → ChromaDB)

## Run ingestion
    from src.ingestion.loaders import load_documents, normalise_documents
    from src.ingestion.chunking import chunk_documents
    from src.ingestion.indexer import index_documents

    docs, errors = load_documents()
    chunks = chunk_documents(normalise_documents(docs))
    index_documents(chunks)
    print(errors)

## Design decisions
| Decision | Reason |
|---|---|
| Load PDFs only, not the TXT mirrors | Avoids 38 duplicate documents |
| Metadata from one manifest file | One place to check required fields |
| Reject a file if metadata is missing, the PDF is unreadable, or the PDF has no text | Bad files never reach the index; each error records the filename and reason |
| Chunk IDs `{document_id}-chunk-{i}` | Re-indexing overwrites chunks instead of duplicating them |
| `reindex_document()` | Deletes one document's chunks and re-adds them after it changes |

## Chunking decision
- Recursive 500 (overlap 100): 7 chunks, 187–482 characters; one clause per chunk.
- Recursive 900 (overlap 100): ___ chunks, ___–___ characters.
- Semantic (80th percentile): headings attach to the previous chunk; needs extra embedding calls.

**Final strategy:** recursive, size 500, overlap 100.

## Vector store
- Embedding model: `gemini-embedding-001`  <!-- CHECK against indexer.py -->
- Collection: `knowledgehub_claims`
- To rebuild: delete the ChromaDB folder and run ingestion again.

## Results
- 19 documents loaded: 6 policies, 5 SOPs, 8 historical claims. 0 rejected.
- 40 chunks indexed. The count is still 40 after a second run, so there are no duplicates.
- After a kernel restart, one chunk from each source group was retrieved with its text and metadata.

## Tests
    python -m pytest tests/unit/test_chunking.py tests/integration/test_chroma_retrieval.py

## Known limitations
- Policies and SOPs have no `effective_date` / `expiry_date` yet, and `metadata.py` doesn't validate dates.
  Once the dates are added, re-index.

# KnowledgeHub — Day 33: Grounded RAG, Hybrid Search and Evaluation

Day 33 answers policy and process questions from the Day 32 ChromaDB index.
Each answer comes with citations, and the system abstains when the evidence is insufficient.

## Pipeline
Question → retrieval (dense / BM25 / hybrid RRF) → top 5 chunks → Gemini (`gemini-3.5-flash-lite`) → answer, citations, abstention

## Files
    src/knowledgehub/
    ├── retrieval/   dense.py, lexical.py, fusion.py, reranker.py, retriever.py
    ├── rag/         prompts.py, chain.py, citations.py, answer_generator.py
    ├── schemas/     documents.py
    └── api/         main.py, routes/knowledge.py
    notebooks/
    ├── 03_dense_sparse_hybrid_rag.ipynb
    └── 04_reranking_and_evaluation.ipynb
    tests/
    ├── integration/test_rag_api.py
    └── evaluation/evaluate_retrieval.py, evaluate_answers.py

## Components
| Component | Implementation |
|---|---|
| Dense | ChromaDB retriever, top 8 |
| BM25 | `BM25Retriever` over the same 40 chunks in ChromaDB, top 8 |
| Hybrid RRF | `EnsembleRetriever` with `c=60` (RRF k=60), duplicates removed by `chunk_id`, top 8 kept |
| Reranker | Cross-encoder code in `reranker.py`, currently disabled (see limitations) |
| Prompt | Answer only from context; cite chunk IDs; label policy / SOP / historical case; historical cases are not policy rules; reply `INSUFFICIENT_EVIDENCE` when evidence is missing |
| Citations | Built only from chunks passed to Gemini |

## Endpoint
    py -m uvicorn src.knowledgehub.api.main:app --reload

Open `http://127.0.0.1:8000/docs` and use `POST /knowledge/query`.
- Request fields: `question` (required), `source_types`, `top_k`, `session_id` (accepted; used from Day 34).
- Response fields: `answer`, `citations`, `retrieved_chunks`, `abstained`, `retrieval_method`.

## Golden set
The trainer-provided set was used unchanged: 9 policy, 7 SOP, 2 historical and 2 unanswerable questions.
The brief suggests 8 / 6 / 4 / 2.

## Retrieval evaluation (18 answerable questions)
| Method | Recall@5 | MRR |
|---|---|---|
| Dense | 0.97 | 0.89 |
| BM25 | 0.89 | 0.69 |
| Hybrid RRF | 0.89 | 0.90 |

## Answer evaluation (7 questions: Q03, Q04, Q11, Q12, Q18, Q19, Q20)
| Method | Citation validity | Faithfulness | Abstention accuracy | Avg latency |
|---|---|---|---|---|
| Dense | 7/7 | 6/7 | 6/7 | 1.36 s |
| BM25 | 7/7 | 7/7 | 5/7 | 1.49 s |
| Hybrid RRF | 7/7 | 7/7 | 6/7 | 1.37 s |

- Faithfulness is judged by Gemini (an LLM-as-judge evaluator).
- Unanswerable questions Q19 and Q20 abstained correctly with every method.

## Findings
- Dense finds the right document most often; hybrid ranks it highest most often.
- BM25 alone is the weakest: it missed the surveyor SOP chunk for Q03.

## How to run
    py -m tests.evaluation.evaluate_retrieval
    py -m tests.evaluation.evaluate_answers
    py -m pytest tests/unit/test_chunking.py tests/integration/test_chroma_retrieval.py tests/integration/test_rag_api.py

Test result: 7 passed.

## Known limitations
- The cross-encoder reranker is disabled because Hugging Face is blocked on the development laptop. Evaluation compares 3 of the 4 required configurations.
- Answer evaluation used 7 of the 20 questions because of the Gemini free-tier limit (15 requests per minute).
- Q12 abstained with all methods: retrieval returned only historical case summaries and missed POL-001.
- Gemini sometimes lists every retrieved chunk in a source summary, so `citations` can include chunks that the main answer doesn't rely on.
- The Gemini judge's faithfulness verdicts vary slightly between runs.

## Day 34: Role Filters and Conversational Retrieval

Officers and reviewers see only the content their role allows, and follow-up questions work without repeating context. Each session keeps its own history.

### What was added

| File | Purpose |
|---|---|
| `src/knowledgehub/retrieval/filters.py` | Role-based access filter, plus `source_type`, `department`, `version` and `effective_date` filters |
| `src/knowledgehub/memory/conversation.py` | In-memory chat history stored per `session_id`, and the follow-up search-query builder |
| `src/knowledgehub/api/dependencies.py` | Reads role and session ID from request headers |
| `src/knowledgehub/retrieval/retriever.py` | Applies the filters before chunks reach Gemini |
| `src/knowledgehub/rag/answer_generator.py` | Builds the search query, saves history, returns debug fields |
| `src/knowledgehub/api/routes/knowledge.py` | Passes role and session to `answer_question` |
| `tests/unit/test_filters.py`, `tests/unit/test_memory.py` | Filter and session-isolation tests |

### Role-based access

| Role | Can see |
|---|---|
| `claims_officer` | `shared`, `claims_officer` |
| `claims_reviewer` | `shared`, `claims_officer`, `claims_reviewer` |
| Missing or unknown | Nothing (fails closed) |

- Filtering runs inside `retrieve()`, before the chunks are given to Gemini. A restricted chunk never reaches the model.
- A chunk with no `access_level` is dropped.
- In the current data, all 8 historical claims (`HIST-001` to `HIST-008`) are `claims_reviewer`. Policies and SOPs are `shared`.
- Role and session ID come from request headers (`X-Role`, `X-Session-Id`), never from the question text or request body.

### Conversational retrieval

Follow-up questions such as "What about theft?" are searched together with the earlier questions from the same session.

1. The search query is the last two earlier user questions plus the new question.
2. Gemini still receives only the original question.
3. After the answer is generated, the question and answer are saved under the `session_id`.
4. Requests with no session ID store no history.

Session history is a separate list per `session_id`, so Session B cannot read Session A's messages.

### API

Start the server:
```powershell
uvicorn src.knowledgehub.api.main:app --reload
```

Request:
```powershell
curl.exe -X POST http://127.0.0.1:8000/knowledge/query `
  -H "Content-Type: application/json" `
  -H "X-Role: claims_officer" `
  -H "X-Session-Id: session-A" `
  -d '{\"question\": \"What about theft?\"}'
```

The response adds two debug fields to the Day 33 response:

| Field | Meaning |
|---|---|
| `rewritten_query` | The search query actually used for retrieval |
| `applied_filters` | The role, the access levels it allows, and any `source_types` filter |

### Demo results

| Check | Result |
|---|---|
| Officer vs reviewer | The officer's results contain only `shared` chunks. The reviewer's results also include `HIST-005-chunk-0`. |
| No role | Returns an empty list. |
| Role + `source_type` | Reviewer with `policy` returns only `POL-001-chunk-4` and `POL-006-chunk-1`. |
| Turn 2: "What about theft?" | Search query was "What is covered under the comprehensive motor policy? What about theft?" The answer cites `POL-001-chunk-1` and `POL-004-chunk-0`. |
| Turn 3: "Does that still apply if the policy expired before the incident?" | Search query contained all three questions. The answer states that cover applies only when the policy is active on the incident date (`POL-001-chunk-0`). |
| Session isolation | Session A holds 6 messages and Session B holds 0. |

### Tests

```powershell
py -m pytest
```
All 15 tests pass:

- 2 Chroma retrieval tests
- 5 API tests, including missing role returning no chunks and follow-ups using the earlier question
- 2 chunking tests
- 4 filter tests: officer, reviewer, missing or unknown role, and combined filters
- 2 memory tests: session isolation and the follow-up query

### Known limitations

- **Roles are trusted headers.** A real deployment would take role and session from a login token. The headers stand in for trusted application context in this exercise.
- **Session history is in memory.** It is lost when the server restarts, and it has no expiry.
- **Follow-up handling is simple concatenation.** It does not use an LLM rewrite, so the search query can contain extra words.
- **Filters run after retrieval.** A restricted chunk can use one of the top results, so a restricted user may receive fewer than `top_k` chunks.
- **`department`, `version` and `effective_date` filters** exist in `filters.py` but are not exposed through the API. Chunks with no `effective_date` are not excluded by the date filter.
- **Reranking is disabled**, as in Day 33.

## Day 35: Gemini Function Calling and Claims Tools

Gemini can now look up claim facts, check coverage and calculate repair estimates by calling Python functions. The application runs the functions, so claim data and coverage rules never come from the model. Every assessment is labelled preliminary, and a human reviewer makes the final decision.

### What was added

| File | Purpose |
|---|---|
| `src/knowledgehub/schemas/tools.py` | Pydantic input schemas and the `validate` helper |
| `src/knowledgehub/tools/claims.py` | `get_claim_details` |
| `src/knowledgehub/tools/policy.py` | `lookup_policy_coverage` (coverage rules in plain Python) |
| `src/knowledgehub/tools/estimates.py` | `calculate_repair_estimate` (reads `rate_card.json`) |
| `src/knowledgehub/tools/knowledge.py` | `search_knowledge`, which wraps the Day 34 RAG |
| `src/knowledgehub/agents/gemini_tool_agent.py` | Tool declarations, the function-call loop and the trace |
| `tests/unit/test_tools.py`, `tests/unit/test_agent.py` | Tool tests and agent-loop tests |
| `notebooks/07_tools_and_langgraph_basics.ipynb` | Demo, 35.1 comparison and 35.3 LangGraph |

### Tools

| Tool | Input | Output |
|---|---|---|
| `get_claim_details` | `claim_id` | Claim status and details, or `CLAIM_NOT_FOUND` |
| `lookup_policy_coverage` | `policy_number`, `incident_date`, `damage_type` | `covered`, `not_covered` or `needs_review`, plus the clause, the rule ID and the reason |
| `calculate_repair_estimate` | `damage_type`, `vehicle_type`, `severity` | Line items, labour, tax, total and assumptions |
| `search_knowledge` | `question` | The Day 34 grounded answer, citations and abstention flag |

- Invalid input returns `INVALID_INPUT` instead of raising an error.
- Coverage is decided by `pick_rule` in `policy.py` over `policies.json` and `coverage_rules.json`. Gemini never decides coverage.
- The same estimate input always gives the same total.

### How the function-call cycle works

1. Gemini proposes a tool call.
2. The application checks the tool exists, validates the arguments and runs the function.
3. The result goes back to Gemini.
4. Gemini writes the explanation.
5. The loop stops after `max_steps` (default 5).

Each call is recorded in a trace with the tool name, arguments, status, error code, duration and result. An unknown tool returns `UNKNOWN_TOOL`, and malformed arguments return `BAD_ARGUMENTS`.

### Roles

`ask_agent(question, role=...)` takes the role from the application, never from the model. It is passed to `search_knowledge`, so the Day 34 filters still apply. A missing or unknown role gets no chunks.

### Run

```powershell
conda activate <your-conda-env>
pip install -r requirements.txt
py -m pytest
```
Then open `notebooks/07_tools_and_langgraph_basics.ipynb` and run the cells from the top.

### Demo results

| Prompt | Behaviour |
|---|---|
| Review `CLM-1004`: status and coverage | `get_claim_details`, then `lookup_policy_coverage`. Result: `needs_review`, rule `OD-ACC-001`, clause `POL-001`. |
| Same claim plus a repair estimate | All three tools were called. Indicative estimate: INR 29,500 (parts 20,500, labour 4,500, tax 4,500). |
| Review `CLM-9999` | `CLAIM_NOT_FOUND`. Gemini reported it without inventing details. |
| "What does the policy say about theft?" | `search_knowledge`, with citations to `POL-004` chunks |
| "Hello, what can you help with?" | No tool call |
| Unknown tool and malformed arguments | `UNKNOWN_TOOL` and `BAD_ARGUMENTS` |

The 29,500 estimate comes from the rate card. The claim record's stored `estimated_damage_amount` is 42,000. They are different figures.

### 35.1: fixed workflow vs agent

- The fixed workflow always runs the same steps in the same order: load the claim, check the policy, explain. Its prompt states that all amounts are in INR.
- The agent chooses its own tools, so it suits open-ended questions.
- With `max_steps=1`, the agent makes one tool call and then stops with "Stopped: step limit reached."
- A fixed workflow is better when the steps are always the same. It is cheaper, faster, easier to test and easier to audit.

### 35.3: LangGraph

A small graph with typed state and two nodes, `load_claim` and `check_policy`, plus one conditional edge. For an unknown claim, the graph ends after `load_claim`.

### Decision log

- Coverage is decided in Python so it is testable and consistent.
- The role is set by the application, because the model could be given the wrong role if it chose it.
- `search_knowledge` reuses `answer_question`, so the Day 34 filters apply to agent searches too.
- The agent tests use a fake model, which makes them fast, free and repeatable.
- The step limit stops the loop from running forever.

### Known limitations

- The trace is kept in memory and printed in the notebook. It is not written to a file.
- The logged arguments are what the model proposed. Validation happens inside each tool.
- Gemini's tool choice and wording are not fully deterministic. The unit tests cover the application's behaviour, and the notebook run shows Gemini's choices.
- The agent is not exposed through the API, and the demo is notebook-based.
- Coverage rules are training examples. `applicable_clauses` holds the policy document ID, because the data has no section numbers.
- The fixed request router (a stretch task) is not implemented.

# Day 36 – Claim Assessment Workflow (LangGraph)

## Goal
Run a claim through a fixed workflow and produce a preliminary assessment for a human reviewer. The workflow never makes a final decision.

## Files
| File | Purpose |
|---|---|
| `src/knowledgehub/workflows/claim_graph.py` | Builds the graph and exposes `run_assessment` |
| `src/knowledgehub/workflows/nodes.py` | One function per workflow step |
| `src/knowledgehub/workflows/routing.py` | Decides the final status from state fields |
| `src/knowledgehub/api/routes/claims.py` | `POST /claims/{claim_id}/preliminary-assessment` |
| `src/knowledgehub/api/main.py` | Includes the knowledge and claims routers |
| `tests/integration/test_claim_graph.py` | Workflow and endpoint tests |

## Workflow
```
load_claim -> check_policy -> retrieve_evidence -> calculate_estimate
           -> prepare_assessment -> route_assessment -> END
```
If `load_claim` cannot find the claim, the workflow stops there with `claim_error`.

| Node | What it does |
|---|---|
| `load_claim` | Loads the claim and stops if it does not exist |
| `check_policy` | Checks whether the policy is active |
| `retrieve_evidence` | Retrieves policy and SOP chunks using the user's role |
| `calculate_estimate` | Calls the estimate tool |
| `prepare_assessment` | Builds the report: summary, citations, missing information, estimate, uncertainty |
| `route_assessment` | Sets the final status |

## State
A single typed state is passed between nodes. Each node returns only the fields it changes. Key fields: `claim`, `policy_result`, `retrieved_evidence`, `estimate`, `missing_information`, `preliminary_report`, `status`, `errors`, `trace`.

## Routing
| Condition | Status |
|---|---|
| Claim not found | `claim_error` |
| Policy expired | `needs_review` |
| Required information missing | `needs_information` |
| Otherwise | `ready_for_human_review` |

Routing reads state fields only. It does not call the model.

## Trace
Every node adds an entry with its name, status, time in seconds and the state fields it updated. The trace is returned by the endpoint.

## Safeguards
- A recursion limit stops runaway loops. It raises `GraphRecursionError`.
- Each run has a `thread_id`, and the state is checkpointed with it.
- The report always says it is preliminary and that a human reviewer decides.

## API
`POST /claims/{claim_id}/preliminary-assessment`
- Returns the preliminary report and the trace.
- Returns 404 when the claim is not found.

## Demo results
| Claim | Result |
|---|---|
| CLM-1004 | `ready_for_human_review` |
| CLM-1005 (expired policy) | `needs_review` |
| CLM-1003 | `needs_information` |
| CLM-9999 | `claim_error` (stops after `load_claim`) |

## Tests
Run from the project root:
```
py -m pytest
```
Result: 34 passed, including 8 in `test_claim_graph.py`. The Day 32–35 tests still pass.

## Notes
- Warnings are the `langchain-community` deprecation notice and the Gemini fixed-temperature notice. Neither affects results.
- No knowledge-graph functionality is included.

# Day 37 – Specialist Agents, Human Review and Memory Boundaries

## Goal
Separate policy interpretation from evidence checking, combine both into one preliminary report, and require a human reviewer to make the next decision. The workflow never approves or settles a claim.

## Files
| File | Purpose |
|---|---|
| `src/knowledgehub/schemas/review.py` | Typed outputs for both specialists and the reviewer decision |
| `src/knowledgehub/workflows/specialists.py` | Supervisor, Policy Specialist, Evidence Specialist, Assessment Coordinator |
| `src/knowledgehub/workflows/review.py` | Creates the review request, pauses with `interrupt()`, applies the decision |
| `src/knowledgehub/workflows/review_graph.py` | Review graph with SQLite checkpointing |
| `src/knowledgehub/workflows/state.py` | `ReviewState`, which extends the Day 36 `ClaimState` |
| `src/knowledgehub/observability/audit.py` | Review, decision, audit and preference tables |
| `src/knowledgehub/memory/long_term.py` | Per-user preference store |
| `src/knowledgehub/api/routes/claims.py` | `POST /claims/{claim_id}/submit-for-review` |
| `src/knowledgehub/api/routes/reviews.py` | `POST /reviews/{review_id}/decision` |
| `src/knowledgehub/api/routes/cases.py` | `GET /cases/{case_id}/audit` |
| `tests/integration/test_human_review.py` | Review branch, audit and isolation tests |
| `notebooks/08_human_review_workflow.ipynb` | Demo |

## Workflow
```
load_claim -> check_policy -> retrieve_evidence -> calculate_estimate -> supervisor
supervisor -> policy_specialist -> supervisor -> evidence_specialist -> supervisor
           -> assessment_coordinator -> create_review_request -> human_review (pause) -> END
```
The Day 36 nodes are reused unchanged. After each specialist finishes, control returns to the supervisor, which decides the next worker.

## Specialists
| Specialist | Receives | Returns | Cannot |
|---|---|---|---|
| Policy Specialist | Claim facts, policy tool result, policy passages (POL) | Applicable clauses, exclusions, conflicts, citations | Calculate estimates or approve claims |
| Evidence Specialist | Claim type, claim evidence, SOP passages | Required, present and missing evidence, next step, citations | Decide coverage |
| Assessment Coordinator | Both findings and the tool results | The merged preliminary report | Change tool outputs |

The estimate and the policy result are copied into the report unchanged. Each specialist has its own typed output model.

## Human review
1. `create_review_request` stores the claim ID, the AI recommendation, the rationale and the evidence references.
2. The graph pauses at `human_review`. The state is saved in the SQLite checkpoint.
3. The reviewer submits one decision:

| Decision | Rule | Resulting status |
|---|---|---|
| `approve` | Accepts the recommendation for the next internal step. This is not claim settlement. | `approved_for_next_step` |
| `override` | Needs a reason and a new recommendation, otherwise 422 | `overridden` |
| `request_more_information` | Needs the list of missing items, otherwise 422. The case stays open. | `open_awaiting_information` |

4. The same thread resumes from its checkpoint.
5. The AI recommendation is stored in `reviews` and never updated. The human decision is stored separately in `decisions`.
6. Each transition is written to the audit table with the actor, old status, new status, detail and timestamp.

A review can be decided only once. A second decision returns 409 and an unknown review returns 404.

## Memory boundaries
| Layer | Where it lives | Scope |
|---|---|---|
| Graph state | Inside the running graph | One run |
| Checkpoint | `storage/checkpoints/reviews.db` | One thread ID |
| Session memory | `memory/conversation.py` | One session ID |
| Long-term case record | `storage/application.db`: reviews, decisions, audit, preferences | Permanent |

Session IDs and claim IDs are kept separate. The demo shows that `officer-a` and `officer-b` see only their own history.

## Retention and deletion
- **Session memory** is held in memory only and is lost when the server restarts.
- **Preferences** hold one non-sensitive value per user, such as summary style. They can be deleted with `delete_preferences`.
- **Reviews, decisions and audit records** are kept as the case record. No automatic deletion is implemented.
- **Checkpoints** contain claim data. They should be protected the same way as the case record.

## Demo results
| Step | Result |
|---|---|
| CLM-1003 submitted | Specialist findings produced, then paused at `human_review` |
| Reviewer requests more information | Resumed on the same thread, case ends as `open_awaiting_information` |
| CLM-1004 override without reason | 422, graph stays paused |
| CLM-1004 override with reason | `overridden`, original AI recommendation `needs_review` preserved |
| Session isolation | `officer-a` and `officer-b` histories do not mix |

## Single agent compared with specialist workflow
| | Day 35 multi-tool agent | Day 37 specialist workflow |
|---|---|---|
| Control | Model chooses tools and order | Fixed routing by the supervisor |
| Run on CLM-1004 | 3 tool calls, free-text answer | 11 nodes, typed findings |
| Review | None | Pause, resume, audit |

The workflow uses more steps. It is justified here because policy and evidence are separate tasks, their outputs need separate audit, and a human must decide before any status change. For a simple lookup, one agent with tools is enough.

## Tests
```
py -m pytest tests/integration/test_human_review.py
py -m pytest
```
`test_human_review.py` has 8 tests: pause with findings, approve, override with and without a reason, request-more-information with and without items, decision edge cases, session isolation, and the long-term preference store. The full suite had 42 passing tests, including the Day 32–36 tests.

## Limitations
- **Reviewer ID is not authentication.** It is a field the reviewer submits. A thread ID or session ID only separates data and does not prove who the user is.
- **`present` evidence is always empty.** The claim data records only missing evidence, so the Evidence Specialist cannot say what has been provided.
- **`exclusions` lists the exclusions the policy tool checked.** It does not say which ones applied.
- **Conditional evidence** such as `police_report_if_required` is shown as an uncertainty note and not as missing evidence.
- **Session memory is in-process** and not shared between server instances.
- **No UI.** The review flow is available through the three endpoints.
- **Specialists are isolated functions inside one graph,** not separate autonomous agents.