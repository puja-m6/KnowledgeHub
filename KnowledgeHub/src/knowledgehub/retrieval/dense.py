from src.knowledgehub.ingestion.indexer import vectorstore

dense_retriever = vectorstore.as_retriever(search_kwargs={"k": 8})