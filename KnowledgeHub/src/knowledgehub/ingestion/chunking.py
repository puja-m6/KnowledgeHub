from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def chunk_documents(docs, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return splitter.split_documents(docs)


def compare_chunk_sizes(docs, sizes=(500, 900)):
    for size in sizes:
        chunks = chunk_documents(docs, chunk_size=size)
        lengths = [len(c.page_content) for c in chunks]
        print(f"size={size} | chunks={len(chunks)} | shortest={min(lengths)} | longest={max(lengths)}")
        print("example chunk:", chunks[1].page_content, "\n")