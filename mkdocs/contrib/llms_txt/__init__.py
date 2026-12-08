"""
Generate an `/llms.txt` file and Markdown versions of pages for LLMs.

See <https://llmstxt.org/>.
"""

from __future__ import annotations

import os
import posixpath
import re
from html import escape
from typing import TYPE_CHECKING
from urllib.parse import quote, urljoin

from mkdocs import utils
from mkdocs.config import base
from mkdocs.config import config_options as c
from mkdocs.contrib.llms_txt import html_to_markdown
from mkdocs.plugins import BasePlugin
from mkdocs.structure.files import File
from mkdocs.structure.nav import Section
from mkdocs.structure.pages import Page

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mkdocs.config.defaults import MkDocsConfig
    from mkdocs.structure import StructureItem
    from mkdocs.structure.files import Files
    from mkdocs.structure.nav import Navigation
    from mkdocs.utils.templates import TemplateContext


class _PluginConfig(base.Config):
    full_output = c.Type(bool, default=False)


class LlmsTxtPlugin(BasePlugin[_PluginConfig]):
    """
    Publish the site's content for LLMs, following the llms.txt proposal.

    Writes a Markdown version of every page to the site, at the page's source
    path (e.g. `about.md`), and an `llms.txt` index at the site root that links
    to them, grouped by navigation section, followed by pages that are not in
    the navigation. With `full_output`, also writes `llms-full.txt` with the
    content of all pages in navigation order.
    """

    def on_files(self, files: Files, *, config: MkDocsConfig) -> None:
        self._files = files
        # Register the index files, so that pages can link to them without a
        # warning. They are placeholders here and written in `on_post_build`.
        names = (
            ["llms.txt", "llms-full.txt"] if self.config.full_output else ["llms.txt"]
        )
        for name in names:
            if files.get_file_from_path(name) is None:
                files.append(File.generated(config, name, content=""))

    def on_nav(self, nav: Navigation, *, config: MkDocsConfig, files: Files) -> None:
        self._nav = nav

    def on_page_content(
        self, html: str, *, page: Page, config: MkDocsConfig, files: Files
    ) -> None:
        if not page.file.inclusion.is_excluded():
            utils.write_file(
                page_markdown(page, html).encode("utf-8"),
                os.path.join(config.site_dir, markdown_path(page)),
            )

    def on_page_context(
        self,
        context: TemplateContext,
        *,
        page: Page,
        config: MkDocsConfig,
        nav: Navigation,
    ) -> TemplateContext:
        # Themes link to the Markdown version with `{{ markdown_url | url }}`.
        if not page.file.inclusion.is_excluded():
            context["markdown_url"] = markdown_path(page)  # type: ignore[typeddict-unknown-key]
        return context

    def on_post_page(self, output: str, *, page: Page, config: MkDocsConfig) -> str:
        """Point readers and agents to the Markdown version and to llms.txt."""
        if page.file.inclusion.is_excluded():
            return output
        links = []
        if not _has_alternate(output, "text/markdown"):
            href = utils.get_relative_url(markdown_path(page), page.url)
            links.append(
                f'<link rel="alternate" type="text/markdown" href="{escape(href)}">'
            )
        if not _has_alternate(output, "text/plain"):
            href = utils.get_relative_url("llms.txt", page.url)
            links.append(
                f'<link rel="alternate" type="text/plain" href="{escape(href)}" title="llms.txt">'
            )
        head_end = output.find("</head>")
        if not links or head_end == -1:
            return output
        return output[:head_end] + "".join(links) + output[head_end:]

    def on_post_build(self, *, config: MkDocsConfig) -> None:
        pages = [p for p in self._nav.pages if not p.file.inclusion.is_excluded()]
        in_nav = {p.file.src_uri for p in self._nav.pages}
        # Pages that are built but not in the navigation, such as blog posts.
        others = [
            f.page
            for f in self._files.documentation_pages()
            if f.page is not None and f.src_uri not in in_nav
        ]
        utils.write_file(
            llms_txt(self._nav.items, config, others).encode("utf-8"),
            os.path.join(config.site_dir, "llms.txt"),
        )
        if self.config.full_output:
            # With `--dirty`, pages that weren't rebuilt have no Markdown.
            content = "\n".join(
                page_markdown(p) for p in pages if p.markdown is not None
            )
            utils.write_file(
                (_header(config) + content).encode("utf-8"),
                os.path.join(config.site_dir, "llms-full.txt"),
            )


def _has_alternate(html: str, media_type: str) -> bool:
    head = html[: html.find("</head>")]
    return any(
        "alternate" in tag and media_type in tag
        for tag in re.findall(r"<link\b[^>]*>", head, flags=re.IGNORECASE)
    )


def markdown_path(page: Page) -> str:
    """The path of a page's Markdown version, relative to the site root."""
    return posixpath.splitext(page.file.src_uri)[0] + ".md"


def page_markdown(page: Page, html: str | None = None) -> str:
    """
    The page's Markdown as processed by plugins, starting with its title.

    Blocks that Markdown extensions turn into generated content, such as
    `mkdocstrings`' `::: identifier`, are replaced by that content in Markdown
    once the page is rendered: `html`, or else the page's `content`.
    """
    markdown = page.markdown or ""
    if html is None:
        html = page.content
    if html is not None:
        markdown = expand_generated(markdown, html)
    if page.content_title is None and page.title:
        # The page has no top-level heading of its own: its title comes from
        # the nav, its metadata or its file name.
        markdown = f"# {page.title}\n\n{markdown}"
    return markdown.strip() + "\n"


# An autodoc block: `::: identifier`, optionally after a heading marker, and
# the indented YAML options that follow it. It may sit in a block quote or be
# indented, e.g. in a list or an admonition: `prefix` is what precedes it.
_AUTODOC = re.compile(r"^(?P<prefix>(?:[ \t]*>)*[ \t]*)(?:#{1,6} *)?::: ?\S.*$")
_FENCE = re.compile(r"^(?:[ \t]*>)*[ \t]*(`{3,}|~{3,})(.*)$")


def _autodoc_blocks(markdown: str) -> list[tuple[int, int, str]]:
    """The spans and prefixes of `::: identifier` blocks, outside fenced code."""
    lines = markdown.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    blocks = []
    fence = None
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\r\n")
        if match := _FENCE.match(line):
            marker, rest = match.groups()
            if fence is None:
                fence = marker
            elif (
                marker[0] == fence[0] and len(marker) >= len(fence) and not rest.strip()
            ):
                fence = None
            i += 1
            continue
        if fence is None and (match := _AUTODOC.match(line)):
            prefix = match["prefix"]
            end = i + 1
            # Options: the following lines, indented further under the same prefix.
            while end < len(lines):
                following = lines[end].rstrip("\r\n")
                if not following.startswith(prefix) or not re.match(
                    r"[ \t]+\S", following[len(prefix) :]
                ):
                    break
                end += 1
            blocks.append((starts[i], starts[end], prefix))
            i = end
            continue
        i += 1
    return blocks


def _generated_objects(html: str) -> list[html_to_markdown.Element]:
    """The outermost objects that `mkdocstrings` rendered, in page order."""
    found = []

    def walk(element: html_to_markdown.Element) -> None:
        for child in element.children:
            if isinstance(child, html_to_markdown.Element):
                if child.tag == "div" and {"doc", "doc-object"} <= set(child.classes):
                    found.append(child)
                else:
                    walk(child)

    walk(html_to_markdown.parse(html))
    return found


def expand_generated(markdown: str, html: str) -> str:
    """
    Replace `::: identifier` blocks with the Markdown of what they rendered.

    The source is kept as it is when the blocks and the rendered objects don't
    match one to one, e.g. if a block was not rendered.
    """
    if ":::" not in markdown:
        return markdown
    spans = _autodoc_blocks(markdown)
    if not spans:
        return markdown
    objects = _generated_objects(html)
    if len(objects) != len(spans):
        return markdown
    for (start, end, prefix), element in reversed(
        list(zip(spans, objects, strict=True))
    ):
        lines = html_to_markdown.convert(element).splitlines()
        text = "".join(
            f"{prefix}{line}".rstrip() + "\n" if line else prefix.rstrip() + "\n"
            for line in lines
        )
        if not markdown[start:end].endswith("\n"):
            text = text.rstrip("\n")
        markdown = markdown[:start] + text + markdown[end:]
    return markdown


def llms_txt(
    items: list[StructureItem], config: MkDocsConfig, others: Sequence[Page] = ()
) -> str:
    """
    Build the llms.txt index, with one list of links per nav section.

    Pages in `others`, which aren't in the nav, are listed last.
    """
    sections: dict[str, list[str]] = {}

    def add_items(items: Sequence[StructureItem], path: tuple[str, ...]) -> None:
        for item in items:
            if isinstance(item, Section):
                add_items(item.children, (*path, item.title))
            elif isinstance(item, Page) and not item.file.inclusion.is_excluded():
                heading = " / ".join(path) or "Pages"
                sections.setdefault(heading, []).append(_link(item, config))

    add_items(items, ())
    others = sorted(others, key=lambda page: page.file.src_uri)
    add_items(others, ("Other pages",))
    output = _header(config)
    for heading, links in sections.items():
        output += f"## {heading}\n\n" + "\n".join(links) + "\n\n"
    return output.rstrip("\n") + "\n"


def _header(config: MkDocsConfig) -> str:
    header = f"# {config.site_name}\n\n"
    if config.site_description:
        header += f"> {config.site_description}\n\n"
    return header


def _link(page: Page, config: MkDocsConfig) -> str:
    # The title is unknown if the page wasn't read, e.g. in a `--dirty` build.
    title = page.title or page.file.name
    title = title.replace("[", r"\[").replace("]", r"\]")
    url = quote(markdown_path(page))
    if config.site_url:
        url = urljoin(config.site_url, url)
    link = f"- [{title}]({url})"
    if description := page.meta.get("description"):
        link += ": " + " ".join(str(description).split())
    return link
