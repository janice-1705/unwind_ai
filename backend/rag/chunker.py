from dataclasses import dataclass
import re


@dataclass
class Chunk:
    """One retrievable passage plus metadata needed for citations."""

    source: str
    chunk_index: int
    line_start: int
    line_end: int
    text: str


def chunk_text(
    text: str,
    source: str,
    chunk_size: int = 120,
    overlap: int = 30,
) -> list[Chunk]:
    """Split text into overlapping word-based windows while keeping formatting."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")
    if overlap < 0 or overlap >= chunk_size:
        # Otherwise step = chunk_size - overlap would be <= 0 (infinite loop).
        raise ValueError("overlap must be >= 0 and less than chunk_size")

    # Match non-whitespace spans with their exact character offsets so we can
    # slice the original string and preserve newlines/indentation in examples.
    tokens = list(re.finditer(r"\S+", text))
    if not tokens:
        return []

    step = chunk_size - overlap
    chunks: list[Chunk] = []
    start = 0

    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        char_start = tokens[start].start()
        char_end = tokens[end - 1].end()

        chunks.append(
            Chunk(
                source=source,
                chunk_index=len(chunks),
                line_start=text.count("\n", 0, char_start) + 1,
                line_end=text.count("\n", 0, char_end) + 1,
                text=text[char_start:char_end],
            )
        )

        # Stop at the end so we don't emit a smaller duplicate tail chunk.
        if end == len(tokens):
            break
        start += step

    return chunks


if __name__ == "__main__":
    sample = (
        "Counted loops run a block a fixed number of times.\n"
        "In Python, range(n) generates numbers from 0 up to n - 1.\n"
        "\n"
        "for i in range(5):\n"
        "    print(i)\n"
        "\n"
        "Watch out for off-by-one bugs: range(5) stops at 4, not 5."
    )

    result = chunk_text(sample, source="loops.md", chunk_size=12, overlap=4)
    print(f"Created {len(result)} chunks:\n")
    for c in result:
        print(f"--- Chunk {c.chunk_index} ({c.source}, lines {c.line_start}-{c.line_end}) ---")
        print(c.text)
        print()