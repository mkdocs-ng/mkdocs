from __future__ import annotations

import html
import json
import logging
import os
import re
import subprocess
from html.parser import HTMLParser
from typing import TYPE_CHECKING

from mkdocs.structure import prerender, render_cache
from mkdocs.utils.rendering import _strip_tags

if TYPE_CHECKING:
    from mkdocs.structure.pages import Page
    from mkdocs.structure.toc import AnchorLink, TableOfContents

try:
    from lunr import lunr  # type: ignore

    haslunrpy = True
except ImportError:  # pragma: no cover - lunr.py is a test dependency
    haslunrpy = False

log = logging.getLogger(__name__)


class SearchIndex:
    """
    Search index is a collection of pages and sections (heading
    tags and their following content are sections).
    """

    def __init__(self, **config) -> None:
        self._entries: list[dict] = []
        self.config = config

    def _find_toc_by_id(self, toc, id_: str | None) -> AnchorLink | None:
        """
        Given a table of contents and HTML ID, iterate through
        and return the matched item in the TOC.
        """
        for toc_item in toc:
            if toc_item.id == id_:
                return toc_item
            toc_item_r = self._find_toc_by_id(toc_item.children, id_)
            if toc_item_r is not None:
                return toc_item_r
        return None

    def _add_entry(
        self, title: str | None, text: str, loc: str, *, normalized: bool = False
    ) -> None:
        """A simple wrapper to add an entry, dropping bad characters."""
        if not normalized:
            text = _normalize_text(text)

        # Strip HTML tags from the title to prevent raw HTML from appearing
        # in search results (which could also be an XSS vector).
        if title is not None:
            title = _strip_tags(title)

        self._entries.append({"title": title, "text": text, "location": loc})

    def add_entry_from_context(self, page: Page) -> None:
        """
        Create a set of entries in the index for a page. One for
        the page itself and then one for each of its' heading
        tags.
        """
        # Only the page title is indexed in 'titles' mode - skip the
        # (comparatively expensive) parse of the page's rendered HTML.
        if self.config["indexing"] == "titles":
            self._add_entry(title=page.title, text="", loc=page.url)
            return

        assert page.content is not None
        cache = render_cache.active
        if cache is None:
            self._add_entries_for_page(page)
            return
        # During `mkdocs serve`, reuse the entries of a page that didn't change.
        key = (
            "search",
            self.config["indexing"],
            page.url,
            page.title,
            page.content,
            _toc_key(page.toc),
        )

        def compute() -> list[dict]:
            start = len(self._entries)
            self._add_entries_for_page(page)
            return self._entries[start:]

        before = len(self._entries)
        entries = cache.memo(key, compute)
        if len(self._entries) == before:
            self._entries.extend(dict(e) for e in entries)

    def _add_entries_for_page(self, page: Page) -> None:
        # Parse the HTML of the page into the text of each section.
        assert page.content is not None
        # `mkdocs build` may have parsed it in another process already.
        texts: _PageTexts | None = prerender.search_texts.pop(page.content, None)
        if texts is not None and type(self) is SearchIndex:
            self._add_page_texts(page, texts)
            return
        parser = _parse_content(page.content)

        # Get the absolute URL for the page, this is then
        # prepended to the urls of the sections
        url = page.url

        # Create an entry for the full page.
        text = (
            parser.stripped_html.rstrip("\n")
            if self.config["indexing"] == "full"
            else ""
        )
        self._add_entry(title=page.title, text=text, loc=url)

        if self.config["indexing"] in ["full", "sections"]:
            for section in parser.data:
                self.create_entry_for_section(section, page.toc, url)

    def _add_page_texts(self, page: Page, texts: _PageTexts) -> None:
        # The same entries as above, from texts that are already normalized.
        url = page.url
        full = self.config["indexing"] == "full"
        self._add_entry(
            title=page.title, text=texts.text if full else "", loc=url, normalized=True
        )
        if self.config["indexing"] in ["full", "sections"]:
            for id_, text in texts.sections:
                toc_item = self._find_toc_by_id(page.toc, id_)
                if toc_item is not None:
                    self._add_entry(
                        title=toc_item.title,
                        text=text if full else "",
                        loc=url + toc_item.url,
                        normalized=True,
                    )

    def create_entry_for_section(
        self, section: ContentSection, toc: TableOfContents, abs_url: str
    ) -> None:
        """
        Given a section on the page, the table of contents and
        the absolute url for the page create an entry in the
        index.
        """
        toc_item = self._find_toc_by_id(toc, section.id)

        text = " ".join(section.text) if self.config["indexing"] == "full" else ""
        if toc_item is not None:
            self._add_entry(title=toc_item.title, text=text, loc=abs_url + toc_item.url)

    def generate_search_index(self) -> str:
        """Python to json conversion."""
        page_dicts = {"docs": self._entries, "config": self.config}
        data = json.dumps(
            page_dicts, sort_keys=True, separators=(",", ":"), default=str
        )

        if self.config["prebuild_index"] in (True, "node"):
            try:
                script_path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), "prebuild-index.js"
                )
                p = subprocess.Popen(
                    ["node", script_path],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    encoding="utf-8",
                )
                idx, err = p.communicate(data)
                if not err:
                    page_dicts["index"] = json.loads(idx)
                    data = json.dumps(page_dicts, sort_keys=True, separators=(",", ":"))
                    log.debug("Pre-built search index created successfully.")
                else:
                    log.warning(f"Failed to pre-build search index. Error: {err}")
            except (OSError, ValueError) as e:
                log.warning(f"Failed to pre-build search index. Error: {e}")
        elif self.config["prebuild_index"] == "python":
            if haslunrpy:
                builder = None
                if not self.config.get("stop_words"):
                    # Build with the stop word filter(s) removed so that words
                    # like 'while', 'if', 'for' or 'from' remain searchable.
                    # See https://github.com/mkdocs/mkdocs/issues/4167
                    from lunr import get_default_builder  # type: ignore

                    builder = get_default_builder(self.config["lang"])
                    for fn in list(builder.pipeline._stack):
                        if "stopWordFilter" in getattr(fn, "label", ""):
                            builder.pipeline.remove(fn)
                lunr_idx = lunr(
                    ref="location",
                    fields=("title", "text"),
                    documents=self._entries,
                    languages=self.config["lang"],
                    builder=builder,
                )
                page_dicts["index"] = lunr_idx.serialize()
                data = json.dumps(page_dicts, sort_keys=True, separators=(",", ":"))
            else:
                log.warning(
                    "Failed to pre-build search index. The 'python' method was specified; "
                    "however, the 'lunr.py' library does not appear to be installed. Try "
                    "installing it with 'pip install lunr'. If you are using any language "
                    "other than English you will also need to install 'lunr[languages]'."
                )

        return data


class ContentSection:
    """
    Used by the ContentParser class to capture the information we
    need when it is parsing the HTML.
    """

    def __init__(
        self,
        text: list[str] | None = None,
        id_: str | None = None,
        title: str | None = None,
    ) -> None:
        self.text = text or []
        self.id = id_
        self.title = title

    def __eq__(self, other):
        return (
            self.text == other.text
            and self.id == other.id
            and self.title == other.title
        )


_HEADER_TAGS = tuple(f"h{x}" for x in range(1, 7))


class ContentParser(HTMLParser):
    """
    Given a block of HTML, group the content under the preceding
    heading tags which can then be used for creating an index
    for that section.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

        self.data: list[ContentSection] = []
        self.section: ContentSection | None = None
        self.is_header_tag = False
        self._stripped_html: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Called at the start of every HTML tag."""
        # We only care about the opening tag for headings.
        if tag not in _HEADER_TAGS:
            return

        # We are dealing with a new header, create a new section
        # for it and assign the ID if it has one.
        self.is_header_tag = True
        self.section = ContentSection()
        self.data.append(self.section)

        for attr in attrs:
            if attr[0] == "id":
                self.section.id = attr[1]

    def handle_endtag(self, tag: str) -> None:
        """Called at the end of every HTML tag."""
        # We only care about the opening tag for headings.
        if tag not in _HEADER_TAGS:
            return

        self.is_header_tag = False

    def handle_data(self, data: str) -> None:
        """Called for the text contents of each tag."""
        self._stripped_html.append(data)

        if self.section is None:
            # This means we have some content at the start of the
            # HTML before we reach a heading tag. We don't actually
            # care about that content as it will be added to the
            # overall page entry in the search. So just skip it.
            return

        # If this is a header, then the data is the title.
        # Otherwise it is content of something under that header
        # section.
        if self.is_header_tag:
            self.section.title = data
        else:
            self.section.text.append(data.rstrip("\n"))

    @property
    def stripped_html(self) -> str:
        return "\n".join(self._stripped_html)


def _toc_key(toc) -> tuple:
    return tuple(
        (item.id, item.title, item.url, _toc_key(item.children)) for item in toc
    )


_HEADER_TAG_SET = frozenset(_HEADER_TAGS)
# Elements whose content `HTMLParser` treats specially, plus comments,
# declarations and processing instructions: HTML with any of these goes to
# `ContentParser`.
_SPECIAL_TAGS = frozenset(
    "script style xmp iframe noembed noframes noscript textarea title plaintext".split()
)
_TAG_RE = re.compile(
    r"""<(?:
        (?P<end>/)(?P<endname>[a-zA-Z][^\t\n\r\f />\x00]*)\s*
        |
        (?P<name>[a-zA-Z][^\t\n\r\f />\x00]*)
        (?P<attrs>(?:\s+[^\s"'>/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)
        \s*/?
    )>""",
    re.VERBOSE,
)
_ATTR_RE = re.compile(
    r"""\s+([^\s"'>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?"""
)


class _ParsedContent:
    def __init__(self) -> None:
        self.data: list[ContentSection] = []
        self._stripped_html: list[str] = []

    @property
    def stripped_html(self) -> str:
        return "\n".join(self._stripped_html)


def _heading_id(attrs: str) -> str | None:
    """The `id` that `HTMLParser` would report for a heading: the last one wins."""
    id_ = None
    for m in _ATTR_RE.finditer(attrs):
        if m.group(1).lower() == "id":
            value = m.group(2)
            if value is None:
                value = m.group(3)
            if value is None:
                value = m.group(4)
            id_ = None if value is None else html.unescape(value)
    return id_


def _fast_parse(content: str) -> _ParsedContent | None:
    """
    Collect the same text and sections as `ContentParser`, much faster.

    Only handles plain, well-formed tags, which is what Markdown produces.
    Returns None for anything else, so that `ContentParser` handles it.
    """
    result = _ParsedContent()
    stripped = result._stripped_html
    section: ContentSection | None = None
    in_header = False
    pos = 0
    n = len(content)
    find = content.find
    match = _TAG_RE.match
    while True:
        lt = find("<", pos)
        end = n if lt < 0 else lt
        if pos < end:
            data = html.unescape(content[pos:end])
            stripped.append(data)
            if section is not None:
                if in_header:
                    section.title = data
                else:
                    section.text.append(data.rstrip("\n"))
        if lt < 0:
            return result
        m = match(content, lt)
        if m is None:
            return None
        if m.group("end"):
            if m.group("endname").lower() in _HEADER_TAG_SET:
                in_header = False
        else:
            name = m.group("name").lower()
            if name in _SPECIAL_TAGS:
                return None
            if name in _HEADER_TAG_SET:
                section = ContentSection(id_=_heading_id(m.group("attrs")))
                result.data.append(section)
                # A self-closing heading, `<h2/>`, ends right away.
                in_header = not m.group(0).endswith("/>")
        pos = m.end()


_SPACES_RE = re.compile(r"[ \t\n\r\f\v]+")


def _normalize_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    return _SPACES_RE.sub(" ", text.strip())


class _PageTexts:
    """The normalized text of a page and of each of its sections, by heading ID."""

    def __init__(self, text: str, sections: list[tuple[str | None, str]]) -> None:
        self.text = text
        self.sections = sections


def _page_texts(content: str) -> _PageTexts:
    """What the search index takes from the HTML of a page, in any `indexing` mode."""
    parsed = _parse_content(content)
    return _PageTexts(
        _normalize_text(parsed.stripped_html.rstrip("\n")),
        [(s.id, _normalize_text(" ".join(s.text))) for s in parsed.data],
    )


def _parse_content(content: str) -> _ParsedContent | ContentParser:
    parsed = _fast_parse(content)
    if parsed is not None:
        return parsed
    parser = ContentParser()
    parser.feed(content)
    parser.close()
    return parser
