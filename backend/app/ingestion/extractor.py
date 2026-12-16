"""Read ordered evidence lines. Original document bytes are retained by the importer."""
from collections import Counter
from dataclasses import dataclass

import pymupdf
from lxml import etree, html


@dataclass(frozen=True)
class Line:
    text: str
    location: int  # One-based PDF page or HTML block.
    heading: str = ""
    side_title: str = ""


def pdf_lines(data: bytes) -> list[Line]:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass or len(doc) > 250:
            raise ValueError("Use an unlocked text PDF with at most 250 pages.")
        pages = []
        sizes = Counter()
        running_headers = Counter()
        for page in doc:
            blocks = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
            pages.append((page.rect, blocks))
            margin_text = set()
            for block in blocks:
                for line in block.get("lines", []):
                    if line["bbox"][1] < page.rect.height * .10 or line["bbox"][3] > page.rect.height * .94:
                        margin_text.add("".join(s["text"] for s in line["spans"]).strip())
                    for span in line["spans"]:
                        sizes[round(span["size"])] += len(span["text"].strip())
            running_headers.update(margin_text)
        if not sizes:
            return []
        body_size = sizes.most_common(1)[0][0]
        result = []
        for number, (rect, blocks) in enumerate(pages, 1):
            margins = []
            body = []
            for block in blocks:
                lines = block.get("lines", [])
                spans = [s for line in lines for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                x, y, right, _ = block["bbox"]
                # Gazette marginal titles sit outside the text column, level with the section.
                if (right < rect.width * .24 or x > rect.width * .76) and max(s["size"] for s in spans) < body_size - 1:
                    title = " ".join("".join(s["text"] for s in line["spans"]) for line in lines)
                    margins.append((y, title))
                    continue
                for line in lines:
                    visible = [s for s in line["spans"] if s["text"].strip()]
                    if not visible:
                        continue
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if running_headers[text] >= 2 and (line["bbox"][1] < rect.height * .10 or line["bbox"][3] > rect.height * .94):
                        continue
                    if max(s["size"] for s in visible) < body_size - .6:
                        if "struck down" in text.lower():
                            body.append((line["bbox"], text, "STATUS NOTE"))
                        continue  # Small-print source annotations remain available in the original.
                    leading = []
                    for span in visible:
                        if span["size"] < body_size - 1 and span["text"].strip().isdigit():
                            continue
                        if not leading and span["text"].strip() == "[":
                            continue
                        if "bold" not in span["font"].lower() and not span["flags"] & 16:
                            break
                        leading.append(span["text"])
                    body.append((line["bbox"], text, "".join(leading)))
            # Some PDFs draw marginal captions and table columns after the page body.
            body.sort(key=lambda item: (round(item[0][1], 1), item[0][0]))
            if not body:
                result.append(Line("Page without readable body text", number, "GAP"))
            for bbox, text, heading in body:
                closest = min(margins, key=lambda m: abs(m[0] - bbox[1]), default=None)
                side = closest[1] if closest and abs(closest[0] - bbox[1]) <= 6 else ""
                result.append(Line(text, number, heading, side))
        return result


def html_lines(data: bytes) -> list[Line]:
    parser = html.HTMLParser(no_network=True, encoding="utf-8" if _is_utf8(data) else None)
    root = html.document_fromstring(data, parser=parser)
    for element in root.xpath("//script|//style|//nav|//header|//footer|//head|//template"):
        element.drop_tree()
    lines = []
    tags = {"p", "div", "li", "section", "article", "tr", "br", *(f"h{i}" for i in range(1, 7))}
    pending = []

    def flush(heading=False):
        value = " ".join("".join(pending).split())
        if value:
            lines.append(Line(value, len(lines) + 1, value if heading else ""))
        pending.clear()

    def walk(node):
        if not isinstance(node.tag, str):
            return
        block = node.tag in tags
        if node.tag == "table":
            flush()
            lines.append(Line("Table available in original HTML", len(lines) + 1, "TABLE"))
            return
        if block:
            flush()
        pending.append(node.text or "")
        for child in node:
            walk(child)
            pending.append(child.tail or "")
        if block:
            flush(node.tag.startswith("h") and node.tag[1:].isdigit())

    walk(root)
    flush()
    return lines


def _is_utf8(data):
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def extract(data, suffix):
    try:
        return pdf_lines(data) if suffix == ".pdf" else html_lines(data)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, etree.ParserError) as exc:
        raise ValueError("The file could not be read as a text PDF or HTML document.") from exc
