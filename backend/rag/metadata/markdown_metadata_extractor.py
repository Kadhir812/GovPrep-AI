from rag.metadata.single_page_extractor import SinglePageMetadataExtractor
from rag.parsing.markdown_parser import MarkdownParser


class MarkdownMetadataExtractor(SinglePageMetadataExtractor):
    def __init__(self) -> None:
        super().__init__(parser=MarkdownParser(), document_type="markdown")
