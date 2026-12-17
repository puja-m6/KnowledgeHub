import json
import re
import time
import pandas as pd
from langchain_core.output_parsers import StrOutputParser
from src.knowledgehub.rag.answer_generator import answer_question
from src.knowledgehub.rag.chain import llm

judge = llm | StrOutputParser()
judge_prompt = """Context:
{context}

Answer:
{answer}

Is every statement in the answer supported by the context? Reply only YES or NO."""

questions = json.load(open("data/evaluation/rag_golden_questions.json"))
selected = ["Q03", "Q04", "Q11", "Q12", "Q18", "Q19", "Q20"]
questions = [q for q in questions if q["id"] in selected]
methods = ["dense", "bm25", "hybrid"]

rows = []
for method in methods:
    for q in questions:
        start = time.time()
        result = answer_question(q["question"], method, top_k=5, role="claims_reviewer")
        latency = time.time() - start

        # Citation validity: every cited chunk was passed to Gemini
        passed = [c["chunk_id"] for c in result["retrieved_chunks"]]
        cited = re.findall(r"[A-Z]+-\d+-chunk-\d+", result["answer"])
        citation_valid = all(c in passed for c in cited)

        # Abstention accuracy: abstain only on unanswerable questions
        should_abstain = q.get("unanswerable", False)
        abstention_correct = result["abstained"] == should_abstain

        # Faithfulness: Gemini checks the answer against the context
        if result["abstained"]:
            faithful = True
        else:
            context = "\n\n".join(c["text"] for c in result["retrieved_chunks"])
            verdict = judge.invoke(judge_prompt.format(context=context, answer=result["answer"]))
            faithful = "YES" in verdict.upper()

        rows.append({"method": method, "id": q["id"], "citation_valid": citation_valid,
                     "faithful": faithful, "abstention_correct": abstention_correct,
                     "latency_s": latency})
        time.sleep(8)

df = pd.DataFrame(rows)
report = df.groupby("method")[["citation_valid", "faithful", "abstention_correct", "latency_s"]].mean()
print(report)
report.to_csv("data/evaluation/answer_report.csv")