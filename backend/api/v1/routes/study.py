from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.dependencies.study import get_study_agent_pipeline
from api.v1.schemas.study import StudyCitationResponse, StudyQueryRequest, StudyQueryResponse
from core.exceptions.answer_generation import AnswerGenerationError
from core.exceptions.embedding import EmbeddingError
from rag.instrumentation.instrumented_study_agent_pipeline import InstrumentedStudyAgentPipeline

router = APIRouter(prefix="/study", tags=["study"])


@router.post("/query", response_model=StudyQueryResponse)
async def query_study_agent(
    request: StudyQueryRequest,
    pipeline: Annotated[InstrumentedStudyAgentPipeline, Depends(get_study_agent_pipeline)],
) -> StudyQueryResponse:
    try:
        result = await pipeline.run(request.question)
    except (EmbeddingError, AnswerGenerationError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return StudyQueryResponse(
        answer=result.answer,
        citations=[StudyCitationResponse.model_validate(citation) for citation in result.citations],
        related_topics=list(result.related_topics),
        confidence=result.confidence_score,
    )
