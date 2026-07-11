from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.dependencies.study import get_available_subjects, get_study_agent_pipeline
from api.v1.schemas.study import (
    StudyCitationResponse,
    StudyQueryRequest,
    StudyQueryResponse,
    StudySubjectsResponse,
)
from core.exceptions.answer_generation import AnswerGenerationError
from core.exceptions.embedding import EmbeddingError
from rag.instrumentation.instrumented_study_agent_pipeline import InstrumentedStudyAgentPipeline

router = APIRouter(prefix="/study", tags=["study"])


@router.post("/query", response_model=StudyQueryResponse)
async def query_study_agent(
    request: StudyQueryRequest,
    pipeline: Annotated[InstrumentedStudyAgentPipeline, Depends(get_study_agent_pipeline)],
) -> StudyQueryResponse:
    # Chunk metadata stores document_id as a string, so the UUIDs are
    # stringified once here at the boundary.
    document_ids = tuple(str(document_id) for document_id in request.document_ids) if request.document_ids else None
    subjects = tuple(request.subjects) if request.subjects else None
    try:
        result = await pipeline.run(request.question, document_ids=document_ids, subjects=subjects)
    except (EmbeddingError, AnswerGenerationError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return StudyQueryResponse(
        answer=result.answer,
        citations=[StudyCitationResponse.model_validate(citation) for citation in result.citations],
        related_topics=list(result.related_topics),
        confidence=result.confidence_score,
    )


@router.get("/subjects", response_model=StudySubjectsResponse)
def list_subjects(
    subjects: Annotated[list[str], Depends(get_available_subjects)],
) -> StudySubjectsResponse:
    """Distinct subjects present in the ingested corpus - the options for
    the Study page's subject selector. Same no-auth posture as the rest of
    this router (deliberate, see /query)."""
    return StudySubjectsResponse(subjects=subjects)
