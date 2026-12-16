import re


def assemble(section):
    """One continuous reading text with source offsets and paragraph-level evidence."""
    pieces = []
    spans = []
    starts = [0]
    offset = 0
    for line in section.lines:
        if pieces:
            offset += 1
            # Keep multi-line clauses together, including across page boundaries.
            if re.match(r"^(?:\d*\[)?\((?:\d+[A-Z]?|[a-z]+)\)\s*|^(?:Provided that|Illustration|Explanation)\b", line.text):
                starts.append(offset)
        pieces.append(line.text)
        spans.append((offset, offset + len(line.text), line.location))
        offset += len(line.text)
    text = " ".join(pieces)
    # Short provisions travel with all their qualifiers and exceptions.
    if len(text) <= 1500:
        return text, spans, [(0, len(text))]
    chunks = [(start, (starts[i+1] - 1 if i+1 < len(starts) else len(text))) for i, start in enumerate(starts)]
    return text, spans, chunks
