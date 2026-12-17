from pydantic import BaseModel


class QueryRequest(BaseModel):
    question: str
    source_types: list[str] | None = None
    top_k: int = 5