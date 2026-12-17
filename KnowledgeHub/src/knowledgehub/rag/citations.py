def format_context(docs):
    text = ""
    for doc in docs:
        m = doc.metadata
        text += f"[{m['chunk_id']}] {m['document_id']} | {m['source_type']} | page {m.get('page')}\n"
        text += doc.page_content + "\n\n"
    return text


def get_citations(answer, docs):
    citations = []
    for doc in docs:
        m = doc.metadata
        if m["chunk_id"] in answer:
            citations.append({
                "chunk_id": m["chunk_id"],
                "document_id": m["document_id"],
                "source_type": m["source_type"],
                "page": m.get("page"),
            })
    return citations