from domain.entities.parsed_document import DocumentMetadata, ParsedDocument, ParsedPage
from domain.interfaces.file_parser import IFileParser
from rag.parsing.heading_utils import extract_headings
from rag.parsing.text_cleaning import clean_page_text


class TxtParser(IFileParser):
    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        text = clean_page_text(content.decode("utf-8"))
        page = ParsedPage(number=1, text=text, headings=extract_headings(text))
        metadata = DocumentMetadata(filename=filename, file_type="txt", total_pages=1)
        return ParsedDocument(metadata=metadata, pages=[page])
