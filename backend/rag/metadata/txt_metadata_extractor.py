from rag.metadata.single_page_extractor import SinglePageMetadataExtractor
from rag.parsing.txt_parser import TxtParser


class TxtMetadataExtractor(SinglePageMetadataExtractor):
    def __init__(self) -> None:
        super().__init__(parser=TxtParser(), document_type="txt")
