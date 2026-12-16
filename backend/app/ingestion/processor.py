import re

from .extractor import Line


def clean(lines):
    """Normalise layout whitespace, preserving numbering, spelling and punctuation."""
    for line in lines:
        text = " ".join(line.text.split())
        if not text or text.isdecimal():
            continue
        if re.fullmatch(r"(?:THE GAZETTE OF INDIA\s*:?\s*EXTRAORDINARY|\[?PART II[—–-]*(?:SEC\..*)?|SEC\.\s*1\])", text, re.I):
            continue
        yield Line(text, line.location, line.heading.strip(), line.side_title.strip())
