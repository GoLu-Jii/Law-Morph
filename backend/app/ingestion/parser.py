import re
from dataclasses import dataclass, field

from .extractor import Line

NUMBER = re.compile(r"^(?:\d*\[)?(?:(?:Section|Rule)\s+)?(\d{1,3}[A-Z]{0,3})\s*[.:—–-]\s*", re.I)
SCHEDULE = re.compile(r"^(?:\d*\[)?(?:THE\s+)?(?:(?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH)\s+)?(?:SCHEDULE|APPENDIX)(?:\s+[IVX]+)?\]?$", re.I)
CHAPTER = re.compile(r"^(?:\d*\[)?(?:CHAPTER|PART)\s+(?:[IVXLC]+|\d+)[A-Z]?(?:\s*[-—].*)?\]?$", re.I)


@dataclass
class Provision:
    number: str
    title: str
    kind: str
    chapter: str
    lines: list[Line] = field(default_factory=list)
    warning: str = ""


def body_lines(lines):
    """Skip an explicitly labelled contents list up to its first repeated body entry."""
    in_contents = False
    first_number = None
    chapter = None
    for line in lines:
        if re.fullmatch(r"(?:TABLE OF )?CONTENTS|ARRANGEMENT OF (?:SECTIONS|RULES)", line.text, re.I):
            in_contents = True
            continue
        if in_contents:
            if CHAPTER.fullmatch(line.text):
                chapter = line
            number = NUMBER.match(line.text)
            if not number:
                continue
            if first_number != number[1]:
                first_number = first_number or number[1]
                continue
            in_contents = False
            if chapter:
                yield chapter
        yield line


def parse(lines, kind, is_html):
    sections = []
    warnings = set()
    seen = set()
    current = None
    chapter = ""
    in_schedule = False
    for line in body_lines(lines):
        text = line.text
        if line.heading in {"GAP", "TABLE"}:
            warning = f"Check source location {line.location}. " + text + "."
            warnings.add(warning)
            if current:
                current.warning = warning
            continue
        if line.heading == "STATUS NOTE":
            reference = re.search(r"\bsection\s+(\d+[A-Z]*)\b", text, re.I)
            for item in sections:
                if reference and item.number == reference[1].upper():
                    item.warning = "The source flags this provision as struck down. See the original page."
            continue
        if re.search(r"[\u0900-\u097f]", text):
            warnings.add("English text indexed. Consult the original for other languages.")
            continue
        if CHAPTER.fullmatch(text) and not in_schedule:
            chapter = text.strip("[]")
            current = None
            continue
        if sections and SCHEDULE.fullmatch(text):
            in_schedule = True
            title = re.sub(r"^\d*\[", "", text).strip("[]")
            if any(item.kind == "Schedule" and item.number == title for item in sections):
                current = None
                continue
            current = Provision(title, title, "Schedule", "", warning="Consult the original for schedule or appendix layout.")
            sections.append(current)
        elif not in_schedule and (match := NUMBER.match(text)) and (
            NUMBER.match(line.heading) or re.search(r"\.\s*[—–]", text) or
            is_html and re.match(r"^(Section|Rule)\s", text, re.I)
        ):
            number = match[1].upper()
            if number in seen:
                warning = f"Repeated {kind.lower()} {number} boundary excluded. Check the original."
                warnings.add(warning)
                next(s for s in sections if s.kind == kind and s.number == number).warning = warning
                current = None
                continue
            seen.add(number)
            title = line.side_title or NUMBER.sub("", line.heading).strip()
            if not title or title[0] in "(0123456789":
                title = re.split(r"[—–:]|\.\s", text[match.end():], maxsplit=1)[0]
            title = re.split(r"[—–]", title, maxsplit=1)[0].strip(" .—–")
            current = Provision(number, title or f"{kind} {number}", kind, chapter)
            sections.append(current)
        if current:
            current.lines.append(line)
    if not any(s.kind == kind for s in sections):
        raise ValueError("No reliable numbered provisions found. Use a text PDF or structured HTML with section headings.")
    for section in sections:
        first, *rest = section.lines
        opening = NUMBER.sub("", " ".join(line.text for line in section.lines[:4]))
        if re.match(r"\[[^\]]*\]\s*(?:omitted|repealed)\b", opening, re.I):
            section.warning = "The source marks this entry as omitted or repealed. See the original."
        if section.kind == "Schedule" or first.side_title or not first.heading:
            continue
        heading = first.heading
        for continuation in rest:
            if not continuation.heading or re.search(r"[.—–:]\s*$", heading):
                break
            heading += " " + continuation.heading
        label = NUMBER.sub("", heading).strip()
        if label and label[0].isalpha():
            section.title = re.split(r"[—–:]", label, maxsplit=1)[0].strip(" .")
    if any(s.kind == "Schedule" for s in sections):
        warnings.add("Schedule and appendix layouts are available in the original and excluded from answers.")
    return sections, sorted(warnings)
