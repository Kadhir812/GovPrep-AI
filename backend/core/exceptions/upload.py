class UploadError(Exception):
    pass


class UnsupportedFileTypeError(UploadError):
    pass


class FileTooLargeError(UploadError):
    pass


class DuplicateDocumentError(UploadError):
    def __init__(self, message: str, document_id: str) -> None:
        super().__init__(message)
        self.document_id = document_id
