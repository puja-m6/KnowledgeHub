import json
from langchain_community.document_loaders import PyPDFLoader
from src.knowledgehub.ingestion.metadata import validate_metadata


def load_documents(manifest_path="data/metadata/document_metadata.json", root="data/raw"):
    docs = []
    errors = []

    for entry in json.load(open(manifest_path)):
        file_name = entry["file_pdf"]

        # 1. check metadata
        ok, reason = validate_metadata(entry)
        if not ok:
            errors.append({"file": file_name, "reason": reason})
            continue

        # 2. load the PDF (one Document per page)
        try:
            pages = PyPDFLoader(f"{root}/{file_name.replace("rag_documents/","")}").load()
        except Exception as e:
            errors.append({"file": file_name, "reason": f"unreadable: {e}"})
            continue

        if not any(p.page_content.strip() for p in pages):
            errors.append({"file": file_name, "reason": "empty file"})
            continue

        # 3. attach metadata to every page
        metadata = {k: v for k, v in entry.items()
                    if v is not None and not k.startswith("file_")}
        for page in pages:
            page.metadata = {**metadata, "source": file_name,
                             "page": page.metadata["page"] + 1}
        docs.extend(pages)

    return docs, errors


def normalise_documents(docs):
    for doc in docs:
        doc.page_content = doc.page_content.strip()
    return docs