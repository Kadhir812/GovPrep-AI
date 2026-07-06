import pymupdf

from domain.entities.parsed_document import DocumentMetadata, ParsedDocument, ParsedPage
from domain.interfaces.file_parser import IFileParser
from rag.parsing.heading_utils import extract_headings
from rag.parsing.text_cleaning import clean_document_pages


class PdfParser(IFileParser):
    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            raw_texts = [page.get_text("text", sort=True) or "" for page in document]

        cleaned_texts = clean_document_pages(raw_texts)

        pages = [
            ParsedPage(number=number, text=text, headings=extract_headings(text))
            for number, text in enumerate(cleaned_texts, start=1)
        ]

        metadata = DocumentMetadata(filename=filename, file_type="pdf", total_pages=len(pages))
        return ParsedDocument(metadata=metadata, pages=pages)
