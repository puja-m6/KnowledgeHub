import json
import pandas as pd
from src.knowledgehub.retrieval.retriever import retrieve

questions = json.load(open("data/evaluation/rag_golden_questions.json"))
methods = ["dense", "bm25", "hybrid"]

rows = []
for method in methods:
    for q in questions:
        if q.get("unanswerable"):
            continue                       # no expected source to find

        docs = retrieve(q["question"], method, top_k=5, role="claims_reviewer")
        found = [d.metadata["document_id"] for d in docs]
        expected = q["expected_sources"]

        # Recall@5: share of expected documents that appear in the top 5
        hits = [s for s in expected if s in found]
        recall = len(hits) / len(expected)

        # Reciprocal rank: 1 / position of the first correct document
        rr = 0
        for position, doc_id in enumerate(found, start=1):
            if doc_id in expected:
                rr = 1 / position
                break

        rows.append({"method": method, "id": q["id"], "recall@5": recall, "MRR": rr})

df = pd.DataFrame(rows)
report = df.groupby("method")[["recall@5", "MRR"]].mean()
print(report)
report.to_csv("data/evaluation/retrieval_report.csv")