from core.exceptions.parsing import UnsupportedFileTypeError
from domain.entities.parsed_document import ParsedDocument
from domain.interfaces.document_parser import IDocumentParser
from domain.interfaces.file_parser import IFileParser
from rag.parsing.markdown_parser import MarkdownParser
from rag.parsing.pdf_parser import PdfParser
from rag.parsing.txt_parser import TxtParser


class DocumentParser(IDocumentParser):
    def __init__(self) -> None:
        self._parsers: dict[str, IFileParser] = {
            "pdf": PdfParser(),
            "txt": TxtParser(),
            "markdown": MarkdownParser(),
        }

    def parse(self, content: bytes, filename: str, file_type: str) -> ParsedDocument:
        parser = self._parsers.get(file_type)
        if parser is None:
            raise UnsupportedFileTypeError(f"No parser registered for file type '{file_type}'")
        return parser.parse(content, filename)
