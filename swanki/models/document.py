"""
swanki/models/document.py
[[swanki.models.document]]
https://github.com/Mjvolk3/Swanki/tree/main/swanki/models/document.py
Test file: tests/test_models_validation.py

Data models for document structure and content representation.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ImageSummary(BaseModel):
    """Structured summary and metadata for an extracted image.

    Represents an image extracted from a document page, including its
    location, URL, descriptive summary, and any text content extracted
    from the image (such as equations or labels).

    Parameters
    ----------
    page_idx : int
        Zero-based page index where the image was found
    image_url : str
        URL or path to the extracted image file
    summary : str
        Detailed description of the image content (up to 300 words)
    extracted_text : str, optional
        Any text or equations extracted from the image via OCR
    alt_text : str
        Alt text for the image
    context : str
        Surrounding text context from the source document

    Raises:
    ------
    ValueError
        If summary exceeds 300 words

    Examples:
    --------
    >>> image = ImageSummary(
    ...     page_idx=5,
    ...     image_url="images/figure_1.png",
    ...     summary="Diagram showing neural network architecture with 3 hidden layers",
    ...     extracted_text="Input Layer -> Hidden Layer 1 -> Hidden Layer 2 -> Output"
    ... )
    """

    model_config = ConfigDict(extra="forbid")

    page_idx: int
    image_url: str
    summary: str = Field(..., description="Detailed description (up to 300 words)")
    perceptual: str | None = Field(
        None,
        description="Perceptual (front-audio) description: only what is visually "
        "present, never the answer. Optional for backward compatibility.",
    )
    extracted_text: str | None = Field(None, description="Any text/equations in image")
    alt_text: str = Field("", description="Alt text for the image")
    context: str = Field("", description="Surrounding text context")

    @field_validator("summary")
    def summary_length(cls, v):
        """Validate that image summary is reasonably sized.

        Ensures the summary doesn't exceed 300 words to maintain
        clarity while allowing for detailed technical descriptions.

        Parameters
        ----------
        v : str
            The summary text to validate

        Returns:
        -------
        str
            The validated summary text

        Raises:
        ------
        ValueError
            If summary exceeds 300 words
        """
        words = len(v.split())
        if words > 300:  # Increased limit for complex technical images
            raise ValueError(f"Summary too long: {words} words")
        return v


PERCEPTUAL_MAX_WORDS = 80
"""Spoken-length budget for a front-card figure description.

The front description is read aloud before the learner answers, so it is dead
time between seeing the question and recalling it. Descriptions ran to ~150
words before this cap, which is roughly a minute of narration per card.
"""

PERCEPTUAL_MAX_CHARS = 700
"""Structural backstop on ``ImageDescription.perceptual``.

Sized to sit just above ``PERCEPTUAL_MAX_WORDS`` of ordinary prose. Exceeding it
raises, which trips the pydantic-ai retry and makes the model shorten -- the cap
is enforced by the schema rather than hoped for from the prompt.
"""


class ImageDescription(BaseModel):
    """Dual description of a figure produced in one vision call.

    The ``perceptual`` half is spoken on a card front: an audio-only learner must
    be able to picture the figure without being handed the answer. The
    ``interpretive`` half is spoken on the card back and feeds the reading/lecture
    landmarks; stating the conclusion there is expected.
    """

    model_config = ConfigDict(extra="forbid")

    perceptual: str = Field(
        max_length=PERCEPTUAL_MAX_CHARS,
        description="Only what is visually present in the figure (shapes, labels, "
        "axes, arrangement, colors, what stands out). NEVER state, name, or imply "
        "the answer to any question the figure supports, or the figure's "
        f"conclusion. Spoken on the card front, so keep it under "
        f"{PERCEPTUAL_MAX_WORDS} words -- it is read aloud.",
    )
    interpretive: str = Field(
        description="Full takeaway summary: what the figure shows and what it "
        "means, plus how it relates to the surrounding text. 2-4 sentences. "
        "Spoken on the card back."
    )


class TableSummary(BaseModel):
    """Structured summary and metadata for an extracted table.

    A table is turned into an audio "landmark" (``Table: <desc>``). When the
    source has a caption it is read verbatim and no summary is generated; when
    it has none, a one-sentence summary describes what the table shows (never
    its cell values).

    Parameters
    ----------
    page_stem : str
        Source page stem (e.g. ``page-4``), used to key the occurrence back to
        its stashed source and cached summary.
    occurrence_idx : int
        Zero-based index of the table within the page, in page order.
    caption : str, optional
        Verbatim caption when the source table had one; ``None`` otherwise.
    summary : str, optional
        Generated one-sentence description; ``None`` when a caption was present.
    source_block : str
        Raw matched table block, kept for audit and idempotent re-fill.
    """

    model_config = ConfigDict(extra="forbid")

    page_stem: str
    occurrence_idx: int
    caption: str | None = Field(None, description="Verbatim caption when present")
    summary: str | None = Field(None, description="Generated one-sentence summary")
    source_block: str = Field("", description="Raw matched table block")

    @field_validator("summary")
    def summary_one_sentence(cls, v):
        """Keep the generated summary to a single short sentence.

        The table landmark is a navigational cue, not a content read, so a
        runaway multi-sentence summary is rejected.
        """
        if v is None:
            return v
        v = v.strip().split("\n")[0]
        if len(v.split()) > 40:
            raise ValueError(f"Table summary too long: {len(v.split())} words")
        return v


class DocumentSummary(BaseModel):
    """Comprehensive summary of a document with metadata.

    Captures the essential information from an academic document including
    bibliographic data, key contributions, methodology, and a structured
    summary. Also maintains dictionaries of acronyms and technical terms
    for reference. Designed to create lecture-style summaries that help
    students deeply understand the material.

    Parameters
    ----------
    title : str
        Document title
    authors : List[str]
        List of author names
    main_topic : str
        Primary topic or field of the document
    key_contributions : List[str]
        Main contributions (max 5 items)
    methodology : str
        Research methodology description
    acronyms : Dict[str, str], optional
        Dictionary mapping acronyms to their definitions
    technical_terms : Dict[str, str], optional
        Dictionary of technical terms and their definitions
    key_equations : List[str], optional
        Important equations with intuitive explanations
    conceptual_framework : str, optional
        How concepts relate to each other
    learning_objectives : List[str], optional
        What students should understand after studying
    summary : str
        Comprehensive lecture-style summary (100-1500 words)

    Attributes:
    ----------
    title : str
        Document title
    authors : List[str]
        Author list
    main_topic : str
        Primary topic
    key_contributions : List[str]
        Key contributions (max 5)
    methodology : str
        Methodology description
    acronyms : Dict[str, str]
        Acronym definitions
    technical_terms : Dict[str, str]
        Technical term definitions
    key_equations : List[str]
        Important equations with explanations
    conceptual_framework : str
        Conceptual relationships
    learning_objectives : List[str]
        Learning goals
    summary : str
        Full summary text

    Raises:
    ------
    ValueError
        If summary is not between 500-1500 words
        If more than 5 key contributions provided

    Examples:
    --------
    >>> doc_summary = DocumentSummary(
    ...     title="Attention Is All You Need",
    ...     authors=["Vaswani, A.", "Shazeer, N.", "Parmar, N."],
    ...     main_topic="Transformer architecture for NLP",
    ...     key_contributions=[
    ...         "Introduced self-attention mechanism",
    ...         "Eliminated recurrence in sequence models",
    ...         "Achieved SOTA on translation tasks"
    ...     ],
    ...     methodology="Architecture design and empirical evaluation",
    ...     acronyms={"NLP": "Natural Language Processing", "SOTA": "State of the Art"},
    ...     technical_terms={
    ...         "self-attention": "Mechanism to relate different positions in a sequence"
    ...     },
    ...     key_equations=[
    ...         "Attention(Q,K,V) = softmax(QK^T/√d_k)V - Computes weighted sum of values based on query-key similarity"
    ...     ],
    ...     conceptual_framework="Transformers replace recurrence with attention mechanisms...",
    ...     learning_objectives=[
    ...         "Understand how self-attention replaces recurrent connections",
    ...         "Explain multi-head attention and its benefits"
    ...     ],
    ...     summary="This comprehensive lecture covers..." # 100-1500 word summary
    ... )
    """

    title: str
    authors: list[str]
    main_topic: str
    key_contributions: list[str] = Field(..., max_length=5)
    methodology: str
    acronyms: dict[str, str] = Field(
        default_factory=dict, description="Acronym definitions"
    )
    technical_terms: dict[str, str] = Field(
        default_factory=dict, description="Technical term definitions"
    )
    key_equations: list[str] = Field(
        default_factory=list, description="Important equations with explanations"
    )
    conceptual_framework: str | None = Field(
        None, description="How concepts relate to each other"
    )
    learning_objectives: list[str] = Field(
        default_factory=list, description="What students should understand"
    )
    summary: str = Field(..., description="100-1500 word summary")

    @field_validator("summary")
    def summary_length(cls, v):
        """Validate document summary length.

        Ensures the summary is appropriate for the document length.
        For shorter documents, allows shorter summaries while maintaining
        quality. For longer documents, encourages comprehensive coverage.

        Parameters
        ----------
        v : str
            The summary text to validate

        Returns:
        -------
        str
            The validated summary text

        Raises:
        ------
        ValueError
            If summary is too short (<100 words) or too long (>1500 words)
        """
        words = len(v.split())
        if words < 100:
            raise ValueError(f"Summary too short: {words} words (minimum 100)")
        if words > 1500:
            raise ValueError(f"Summary too long: {words} words (maximum 1500)")
        return v


class FrontMatterPlan(BaseModel):
    """Which opening blocks of a document a read-aloud should leave out."""

    drop_blocks: list[int] = Field(
        default_factory=list,
        description=(
            "Numbers of the blocks that are publication metadata, not the "
            "document's own content."
        ),
    )
    byline_block: int | None = Field(
        default=None,
        description=(
            "Number of the block holding the author list, or null if there is "
            "none. If the list appears more than once, the fullest one."
        ),
    )
    author_names: list[str] = Field(
        default_factory=list,
        description=(
            "The authors' names in order, as plain names with no affiliation "
            "numbers, symbols or degrees."
        ),
    )
