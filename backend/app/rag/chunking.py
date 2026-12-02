"""Structure-aware chunking: split on Markdown headings, then paragraphs, with a small overlap."""

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


@dataclass(frozen=True)
class Chunk:
    position: int
    heading: str
    text: str


def _sections(text: str) -> list[tuple[str, str]]:
    """(heading path, body) pairs. Text before any heading has an empty path."""
    out: list[tuple[str, str]] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []
    in_fence = False

    def flush() -> None:
        content = "\n".join(body).strip()
        if content:
            out.append((" > ".join(h for _, h in path), content))
        body.clear()

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, m.group(2)))
        else:
            body.append(line)
    flush()
    return out


def _pieces(body: str, limit: int) -> list[str]:
    """Paragraphs, with any paragraph longer than the limit cut on sentence or word boundaries."""
    pieces: list[str] = []
    for para in re.split(r"\n\s*\n", body):
        para = para.strip()
        while len(para) > limit:
            cut = max(para.rfind(". ", 0, limit), para.rfind(" ", 0, limit))
            cut = cut + 1 if cut > limit // 3 else limit
            pieces.append(para[:cut].strip())
            para = para[cut:].strip()
        if para:
            pieces.append(para)
    return pieces


def chunk_text(text: str, max_chars: int = 900, overlap: int = 120) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, body in _sections(text):
        current = ""
        for piece in _pieces(body, max_chars):
            if current and len(current) + len(piece) + 2 > max_chars:
                chunks.append(Chunk(len(chunks), heading, current))
                tail = current[-overlap:] if overlap else ""
                current = (tail.split(" ", 1)[-1] + "\n\n" + piece) if tail else piece
            else:
                current = f"{current}\n\n{piece}" if current else piece
        if current:
            chunks.append(Chunk(len(chunks), heading, current))
    return chunks
