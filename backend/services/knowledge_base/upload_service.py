import asyncio
import hashlib
from pathlib import Path
from typing import Protocol

from core.config.settings import Settings
from core.exceptions.upload import DuplicateDocumentError, FileTooLargeError, UnsupportedFileTypeError
from domain.entities.document import Document, DocumentSource
from domain.interfaces.document_repository import IDocumentRepository

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".txt": "txt",
    ".md": "markdown",
}


class ReadableUpload(Protocol):
    filename: str | None
    content_type: str | None

    async def read(self, size: int = -1) -> bytes: ...


class UploadService:
    def __init__(self, document_repository: IDocumentRepository, settings: Settings) -> None:
        self._documents = document_repository
        self._settings = settings

    async def upload(self, file: ReadableUpload) -> Document:
        if not file.filename:
            raise UnsupportedFileTypeError("Filename is required")

        extension = Path(file.filename).suffix.lower()
        file_type = ALLOWED_EXTENSIONS.get(extension)
        if file_type is None:
            raise UnsupportedFileTypeError(
                f"Unsupported file type '{extension}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
            )

        max_bytes = self._settings.max_upload_size_mb * 1024 * 1024
        content = await file.read(max_bytes + 1)
        if len(content) > max_bytes:
            raise FileTooLargeError(f"File exceeds the {self._settings.max_upload_size_mb}MB limit")

        content_hash = hashlib.sha256(content).hexdigest()

        existing = await self._documents.get_by_hash(content_hash)
        if existing is not None:
            raise DuplicateDocumentError(
                "A document with identical content already exists", document_id=str(existing.id)
            )

        document = await self._documents.create(
            title=Path(file.filename).stem,
            filename=file.filename,
            file_type=file_type,
            source=DocumentSource.UPLOAD,
            hash_=content_hash,
        )

        destination = Path(self._settings.upload_dir) / f"{document.id}{extension}"
        await asyncio.to_thread(self._write_file, destination, content)

        return document

    @staticmethod
    def _write_file(destination: Path, content: bytes) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
