"""Cutting a page into pieces (chunks) small enough to search well."""

from embr_api.library.chunking import ChunkDraft, chunk_page, embedding_text
from embr_api.library.extract import ExtractedPage, Section


def _words(count: int, word: str = "word") -> str:
    return " ".join([word] * count)


def _sentences(count: int) -> str:
    """`count` ten-word sentences in one paragraph."""
    return " ".join(f"{_words(9)} end." for _ in range(count))


def _word_count(text: str) -> int:
    return len(text.split())


def test_short_section_is_one_chunk() -> None:
    page = ExtractedPage("T", (Section("Overview", ("First paragraph.", "Second paragraph.")),))

    assert chunk_page(page) == [
        ChunkDraft(position=0, heading="Overview", text="First paragraph.\n\nSecond paragraph.")
    ]


def test_long_section_splits_at_paragraphs() -> None:
    paragraphs = (_words(150, "a"), _words(150, "b"), _words(150, "c"))
    page = ExtractedPage("T", (Section("Treatments", paragraphs),))

    chunks = chunk_page(page)

    assert [_word_count(chunk.text) for chunk in chunks] == [300, 150]
    assert chunks[0].text == f"{paragraphs[0]}\n\n{paragraphs[1]}"
    assert chunks[1].text == paragraphs[2]
    assert {chunk.heading for chunk in chunks} == {"Treatments"}


def test_one_huge_paragraph_splits_at_sentences() -> None:
    page = ExtractedPage("T", (Section("Causes", (_sentences(70),)),))

    chunks = chunk_page(page)

    assert len(chunks) == 3
    assert all(_word_count(chunk.text) <= 300 for chunk in chunks)
    assert all(chunk.text.endswith("end.") for chunk in chunks)
    assert sum(_word_count(chunk.text) for chunk in chunks) == 700


def test_the_rest_of_a_huge_paragraph_shares_a_chunk_with_the_next() -> None:
    page = ExtractedPage("T", (Section("Causes", (_sentences(35), "Short one.")),))

    chunks = chunk_page(page)

    assert [_word_count(chunk.text) for chunk in chunks] == [300, 52]
    assert chunks[1].text.endswith("end.\n\nShort one.")


def test_positions_count_across_the_page() -> None:
    page = ExtractedPage(
        "T",
        (
            Section("One", (_words(200, "a"), _words(200, "b"))),
            Section("Two", ("Short.",)),
        ),
    )

    chunks = chunk_page(page)

    assert [(chunk.position, chunk.heading) for chunk in chunks] == [
        (0, "One"),
        (1, "One"),
        (2, "Two"),
    ]


def test_embedding_text_puts_title_and_heading_first() -> None:
    chunk = ChunkDraft(position=0, heading="Symptoms", text="Joint pain.")

    assert embedding_text("Rheumatoid Arthritis", chunk) == (
        "Rheumatoid Arthritis\nSymptoms\n\nJoint pain."
    )
