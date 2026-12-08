"""
Turn the HTML that Markdown extensions generate back into Markdown.

Used for content that exists only after rendering, such as the API
documentation that `mkdocstrings` generates from `::: identifier` blocks. The
rest of a page keeps its source Markdown. Covers the HTML those extensions
produce: headings, paragraphs, lists, tables, code, links and emphasis.
Anything else keeps its text.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

_VOID = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "wbr",
    }
)
_BLOCK = frozenset(
    {
        "address", "article", "aside", "blockquote", "dd", "details", "div", "dl", "dt",
        "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
        "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "summary",
        "table", "ul",
    }
)  # fmt: skip
_LIST_ITEM = re.compile(r"(?:-|\d+\.) ")
# Never part of the text a reader needs.
_SKIP = frozenset({"button", "script", "style", "template", "svg", "noscript"})


class Element:
    def __init__(self, tag: str, attrs: dict[str, str]) -> None:
        self.tag = tag
        self.attrs = attrs
        self.children: list[Element | str] = []

    @property
    def classes(self) -> list[str]:
        return self.attrs.get("class", "").split()

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("", {})
        self.stack = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = Element(tag, {k: v or "" for k, v in attrs})
        self.stack[-1].children.append(element)
        if tag not in _VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.stack[-1].children.append(Element(tag, {k: v or "" for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse(html: str) -> Element:
    """Parse an HTML fragment into a tree of `Element`s and strings."""
    builder = _TreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


def convert(element: Element) -> str:
    """The Markdown for an element and its descendants."""
    return "\n\n".join(_blocks(element)).strip() + "\n"


def _skipped(element: Element) -> bool:
    if element.tag in _SKIP:
        return True
    classes = element.classes
    # Permalink anchors next to headings, and the source code of an object.
    if element.tag == "a" and "headerlink" in classes:
        return True
    if element.tag == "details" and "mkdocstrings-source" in classes:
        return True
    return element.attrs.get("aria-hidden") == "true" and not element.text().strip()


def _blocks(element: Element) -> list[str]:
    """Render the children of a block container as a list of Markdown blocks."""
    blocks: list[str] = []
    run: list[Element | str] = []

    def flush() -> None:
        text = _inline_children(run).strip()
        if text:
            blocks.append(text)
        run.clear()

    for child in element.children:
        if isinstance(child, Element) and child.tag in _BLOCK and not _skipped(child):
            flush()
            if child.tag == "pre":
                blocks.append(_code_block(child, element))
            else:
                blocks.extend(_block(child))
        else:
            run.append(child)
    flush()
    return blocks


def _block(element: Element) -> list[str]:
    tag = element.tag
    if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        text = _inline(element).strip()
        return [f"{'#' * int(tag[1])} {text}"] if text else []
    if tag == "pre":
        return [_code_block(element)]
    if tag in {"ul", "ol"}:
        return [_list(element)] if element.children else []
    if tag == "table":
        table = _table(element)
        return [table] if table else []
    if tag == "blockquote":
        inner = "\n\n".join(_blocks(element))
        return (
            ["\n".join(f"> {line}".rstrip() for line in inner.splitlines())]
            if inner
            else []
        )
    if tag == "hr":
        return ["---"]
    if tag in {"summary", "dt"}:
        text = _inline(element).strip()
        return [f"**{text}**"] if text else []
    return _blocks(element)


def _code_block(pre: Element, parent: Element | None = None) -> str:
    code = pre.text().strip("\n")
    language = ""
    # Highlighters put the language on the `pre`, its `code` or a wrapping `div`.
    elements = [pre] + [c for c in pre.children if isinstance(c, Element)]
    if parent is not None:
        elements.append(parent)
    for element in elements:
        for name in element.classes:
            if name.startswith("language-"):
                language = name[len("language-") :]
                break
    if not language:
        # Some highlighters don't name the language: recognize the usual cases.
        if parent is not None and "doc-signature" in parent.classes:
            language = "python"
        elif code.startswith(">>> "):
            language = "pycon"
    fence = "```"
    while fence in code:
        fence += "`"
    return f"{fence}{language}\n{code}\n{fence}"


def _list(element: Element, depth: int = 0) -> str:
    items = []
    number = int(element.attrs.get("start", "1") or "1")
    for child in element.children:
        if not isinstance(child, Element) or child.tag != "li":
            continue
        marker = f"{number}." if element.tag == "ol" else "-"
        number += 1
        body = ""
        for block in _blocks(child):
            # A nested list follows its item's text directly: a tight list.
            separator = "\n" if _LIST_ITEM.match(block) else "\n\n"
            body = f"{body}{separator}{block}" if body else block
        lines = body.splitlines() or [""]
        indent = " " * 4
        rendered = [f"{marker} {lines[0]}".rstrip()]
        rendered += [f"{indent}{line}".rstrip() if line else "" for line in lines[1:]]
        items.append("\n".join(rendered))
    return "\n".join(items)


def _rows(element: Element) -> list[Element]:
    rows = []
    for child in element.children:
        if isinstance(child, Element):
            if child.tag == "tr":
                rows.append(child)
            elif child.tag in {"thead", "tbody", "tfoot"}:
                rows.extend(_rows(child))
    return rows


def _cell(cell: Element) -> str:
    text = " ".join(_blocks(cell))
    return re.sub(r"\s+", " ", text).replace("|", r"\|").strip()


def _table(element: Element) -> str:
    rows = [
        [
            _cell(c)
            for c in row.children
            if isinstance(c, Element) and c.tag in {"th", "td"}
        ]
        for row in _rows(element)
    ]
    rows = [row for row in rows if row]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return "\n".join(lines)


def _inline_children(children: list[Element | str]) -> str:
    out = []
    for child in children:
        if isinstance(child, str):
            out.append(child)
        elif not _skipped(child):
            out.append(_inline(child))
    return re.sub(r"[ \t\r\n]+", " ", "".join(out))


def _code_span(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    if not text.strip():
        return ""
    ticks = "`"
    while ticks in text:
        ticks += "`"
    pad = " " if ticks != "`" or text.startswith("`") or text.endswith("`") else ""
    return f"{ticks}{pad}{text}{pad}{ticks}"


def _inline(element: Element) -> str:
    tag = element.tag
    if _skipped(element):
        return ""
    if tag == "br":
        return "\n"
    if tag == "code":
        return _code_span(element.text())
    if tag == "img":
        alt = element.attrs.get("alt", "")
        src = element.attrs.get("src", "")
        return f"![{alt}]({src})" if src else alt
    if tag in _BLOCK:
        # A block inside inline content, e.g. a paragraph in a table cell.
        return " " + " ".join(_blocks(element)) + " "
    text = _inline_children(element.children)
    stripped = text.strip()
    if not stripped:
        return text
    if tag in {"strong", "b"} or "doc-section-title" in element.classes:
        return f"**{stripped}**"
    if tag in {"em", "i"}:
        return f"*{stripped}*"
    if tag == "a":
        href = element.attrs.get("href", "")
        if href and not href.startswith("#"):
            return f"[{stripped}]({href})"
    return text
