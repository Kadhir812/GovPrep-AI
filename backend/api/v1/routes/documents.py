import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status

from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.documents import get_document_service, get_upload_service, run_ingestion_pipeline
from api.v1.schemas.documents import DocumentListResponse, DocumentProgressResponse, DocumentResponse
from core.config.settings import Settings, get_settings
from core.exceptions.document import DocumentNotFoundError
from core.exceptions.upload import DuplicateDocumentError, FileTooLargeError, UnsupportedFileTypeError
from domain.entities.document import Document
from domain.entities.document_progress import DocumentProgress
from domain.entities.user import User
from services.knowledge_base.document_service import DocumentService
from services.knowledge_base.upload_service import UploadService

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    background_tasks: BackgroundTasks,
    upload_service: Annotated[UploadService, Depends(get_upload_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> Document:
    try:
        document = await upload_service.upload(file)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
        ) from exc
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)
        ) from exc
    except DuplicateDocumentError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": str(exc), "document_id": exc.document_id},
        ) from exc

    background_tasks.add_task(run_ingestion_pipeline, document, settings)
    return document


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentListResponse:
    documents, total = await document_service.list_documents(limit=limit, offset=offset)
    return DocumentListResponse(items=documents, total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> Document:
    try:
        return await document_service.get_document(document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{document_id}/progress", response_model=DocumentProgressResponse)
async def get_document_progress(
    document_id: uuid.UUID,
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> DocumentProgress:
    try:
        return await document_service.get_progress(document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    try:
        await document_service.delete_document(document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
