from fastapi import APIRouter, Depends
from src.knowledgehub.schemas.documents import QueryRequest
from src.knowledgehub.api.dependencies import get_context
from src.knowledgehub.rag.answer_generator import SearchUnavailable, answer_question
from src.knowledgehub.reliability.http import http_error


router = APIRouter()


@router.post("/knowledge/query")
def query_knowledge(request: QueryRequest, context: dict = Depends(get_context)):
    try:
        return answer_question(
            request.question,
            top_k=request.top_k,
            source_types=request.source_types,
            role=context["role"],
            session_id=context["session_id"],
        )
    except SearchUnavailable as error:
        raise http_error(error.args[0])
