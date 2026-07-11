from domain.entities.structured_document import DocumentSection
from rag.structuring.subject_rules import (
    BookSubjectProfile,
    MULTI_BOOK_DEFAULT_SUBJECT,
    UNKNOWN_BOOK_SUBJECT,
    assign_section_subjects,
    infer_book_subject,
)


def _sections(*texts: str) -> list[DocumentSection]:
    """Consecutive sections whose abs_start offsets mirror how
    DocumentStructurer lays sections out over the combined text."""
    sections: list[DocumentSection] = []
    cursor = 0
    for text in texts:
        sections.append(
            DocumentSection(
                heading_path=(),
                text=text,
                content_type="concept",
                page_start=1,
                page_end=1,
                abs_start=cursor,
            )
        )
        cursor += len(text) + 2  # +2 for the joiner the structurer inserts
    return sections


class TestInferBookSubject:
    def test_class_6_to_10_social_science_is_multi_subject(self):
        for filename in (
            "Std_6_Social_Science_Term_1_EM.pdf",
            "Class 10 Social Science English Medium.pdf",
            "std-8-social-science-2024.pdf",
        ):
            assert infer_book_subject(filename) == BookSubjectProfile(
                default_subject=MULTI_BOOK_DEFAULT_SUBJECT, multi_subject=True
            )

    def test_class_11_and_12_political_science_are_single_subject(self):
        for filename in (
            "Class_11_Political_Science_English_2024_Edition.pdf",
            "Class 12 Political Science.pdf",
        ):
            assert infer_book_subject(filename) == BookSubjectProfile(
                default_subject="political science", multi_subject=False
            )

    def test_indian_polity_is_single_subject(self):
        assert infer_book_subject("indian-polity-8_compress_removed.pdf") == BookSubjectProfile(
            default_subject="indian polity", multi_subject=False
        )

    def test_standalone_discipline_books_get_their_own_subject(self):
        assert infer_book_subject("Class_9_Economics.pdf").default_subject == "economics"
        assert infer_book_subject("Class_9_Economics.pdf").multi_subject is False

    def test_unknown_filename_falls_back_to_general(self):
        assert infer_book_subject("some_random_notes.pdf") == BookSubjectProfile(
            default_subject=UNKNOWN_BOOK_SUBJECT, multi_subject=False
        )


class TestSingleSubjectAssignment:
    def test_every_section_gets_the_book_subject(self):
        sections = _sections("Intro prose.", "More prose.", "Even a line saying\nHISTORY\nchanges nothing.")

        tagged = assign_section_subjects(sections, "Class_11_Political_Science.pdf")

        assert [section.subject for section in tagged] == ["political science"] * 3

    def test_unknown_book_sections_get_general(self):
        tagged = assign_section_subjects(_sections("Some text."), "mystery.pdf")

        assert tagged[0].subject == UNKNOWN_BOOK_SUBJECT


# A realistic multi-subject front matter: contents entries end in page
# numbers; the real HISTORY divider stands alone at the tail.
_FRONT_MATTER = (
    "CONTENTS\n"
    "HISTORY\n"
    "1. Ancient Civilizations 1\n"
    "2. Great Thinkers 12\n"
    "GEOGRAPHY\n"
    "1. Maps and Landforms 25\n"
    "2. The Universe 33\n"
    "CIVICS\n"
    "1. Local Government 40\n"
    "2. Understanding Democracy 47\n"
    "ECONOMICS\n"
    "1. Basic Economic Activities 55\n"
    "2. Wants and Needs 60\n"
    "Preface: this volume covers four disciplines.\n"
    "HISTORY"
)

_MULTI_FILENAME = "Std_6_Social_Science_Term_1.pdf"


class TestMultiSubjectAssignment:
    def test_divider_boundaries_assign_subjects_in_order(self):
        sections = _sections(
            _FRONT_MATTER,
            "Ancient people settled near rivers and built the first cities.",
            "Their trade routes connected distant settlements.\nGEOGRAPHY",
            "Maps represent the physical world at a reduced scale for study.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert [section.subject for section in tagged] == [
            MULTI_BOOK_DEFAULT_SUBJECT,  # front matter: before the first divider
            "history",  # after the trailing HISTORY divider
            "history",  # GEOGRAPHY banner in this section's tail doesn't relabel it
            "geography",  # ...but relabels everything after it
        ]

    def test_divider_opening_a_section_covers_that_section(self):
        sections = _sections(
            _FRONT_MATTER,
            "River-valley civilizations flourished for centuries.",
            "CIVICS\nLocal bodies handle sanitation, water supply, and roads.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert tagged[2].subject == "civics"

    def test_toc_group_headers_do_not_create_boundaries(self):
        """The four TOC banners in the front matter (each followed by
        page-numbered entries) must not relabel anything - without the TOC
        guard, the last TOC banner (ECONOMICS) would win until the first
        real divider."""
        sections = _sections(_FRONT_MATTER, "History content after the divider.")

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert tagged[1].subject == "history"

    def test_clustered_subject_listing_is_not_a_boundary(self):
        """An enumeration of the disciplines ("branches of social science")
        without page numbers: distinct uppercase banners within one page of
        each other are a listing, never dividers. Uses ALL-CAPS lines
        (rather than Title Case) so the listing guard is still the thing
        actually being exercised under the uppercase-strict banner rule -
        Title Case lines wouldn't even reach candidate status to test it."""
        sections = _sections(
            _FRONT_MATTER,
            "The branches are:\nHISTORY\nGEOGRAPHY\nCIVICS\nECONOMICS\nEach is studied separately.",
            "More history content follows here.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert [section.subject for section in tagged[1:]] == ["history", "history"]

    def test_prose_mentioning_a_subject_is_not_a_boundary(self):
        sections = _sections(
            _FRONT_MATTER,
            "The history of Tamil Nadu spans millennia. Geography shaped it.",
            "Continued discussion of early settlements.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert [section.subject for section in tagged[1:]] == ["history", "history"]

    def test_banner_matching_requires_exact_uppercase(self):
        """Real Samacheer Kalvi divider pages are consistently ALL-CAPS; a
        standalone Title Case line elsewhere in the book must never be
        mistaken for one. Regression for the uppercase-strict tightening
        (2026-07-11) - the old case-insensitive rule would have relabeled
        this section to geography."""
        sections = _sections(
            _FRONT_MATTER,
            "Settlement patterns of early humans.",
            "End of the discipline.\nGeography",
            "Landforms and their formation processes.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert tagged[3].subject == "history"  # unchanged - "Geography" is not a real divider

    def test_mixed_case_standalone_lines_are_ignored(self):
        """Discriminating test: sections start on 'geography' (via a real
        GEOGRAPHY divider), then a candidate HISTORY-shaped line of varying
        case is inserted. If the candidate were treated as a real divider
        the following section would flip to 'history' - it must not, for
        every non-exact-uppercase variant."""
        for variant in ("History", "history", "HiStOrY", "History:"):
            sections = _sections(
                _FRONT_MATTER,
                "GEOGRAPHY\nOpening geography content.",
                f"More geography content.\n{variant}",
                "Content after the candidate line.",
            )

            tagged = assign_section_subjects(sections, _MULTI_FILENAME)

            assert tagged[3].subject == "geography", variant  # candidate never matched

    def test_uppercase_banner_with_trailing_colon_still_matches(self):
        """The one form of punctuation the pattern deliberately tolerates:
        a trailing colon on an otherwise exact-uppercase banner line."""
        sections = _sections(
            _FRONT_MATTER,
            "GEOGRAPHY\nOpening geography content.",
            "More geography content.\nHISTORY:",
            "Content after the real divider.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert tagged[3].subject == "history"  # exact uppercase + trailing colon IS a real divider

    def test_embedded_subject_words_inside_headings_are_ignored(self):
        """A subject word that is part of a longer heading/line, even in
        caps, must not match - only a line whose ENTIRE content (after
        trimming whitespace/colon) is the bare subject name counts."""
        sections = _sections(
            _FRONT_MATTER,
            "Opening content for this section.",
            "UNIT 1 HISTORY\nGEOGRAPHY AND ENVIRONMENT\nSome body text follows.",
            "Trailing content.",
        )

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        # Neither embedded line is a real divider - stays on the book default
        # inherited from _FRONT_MATTER (before its own trailing HISTORY divider).
        assert [section.subject for section in tagged[1:]] == ["history", "history", "history"]

    def test_multi_subject_book_without_detectable_dividers_keeps_default(self):
        """Honest fallback: if no divider survives the guards, every section
        keeps the book-level subject rather than a fabricated one."""
        sections = _sections("Just prose.", "More prose.")

        tagged = assign_section_subjects(sections, _MULTI_FILENAME)

        assert [section.subject for section in tagged] == [MULTI_BOOK_DEFAULT_SUBJECT] * 2


class TestNonEmptyGuarantee:
    def test_every_section_subject_is_non_empty_for_every_book_family(self):
        sections = _sections(_FRONT_MATTER, "Content one.", "Content two.\nGEOGRAPHY", "Content three.")
        for filename in (
            "Std_6_Social_Science.pdf",
            "Class_11_Political_Science.pdf",
            "indian-polity.pdf",
            "unrecognizable.pdf",
        ):
            tagged = assign_section_subjects(sections, filename)

            assert all(section.subject for section in tagged), filename
