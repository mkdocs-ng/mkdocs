from __future__ import annotations

import enum
import logging
import posixpath
import re
import warnings
from html import escape as html_escape
from html import unescape as html_unescape
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote as urlunquote
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree as etree

import markdown
import markdown.extensions.toc
import markdown.htmlparser  # type: ignore
import markdown.postprocessors
import markdown.treeprocessors
import markdown.util
from markdown.util import AMP_SUBSTITUTE

from mkdocs import utils
from mkdocs.structure import StructureItem
from mkdocs.structure.files import InclusionLevel
from mkdocs.structure.toc import get_toc
from mkdocs.utils import (
    get_build_date,
    get_markdown_title,
    meta,
    weak_property,
)
from mkdocs.utils.rendering import get_heading_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, MutableMapping, Sequence

    from mkdocs.config.defaults import MkDocsConfig
    from mkdocs.structure.files import File, Files
    from mkdocs.structure.toc import TableOfContents


log = logging.getLogger(__name__)

_HTML_PLACEHOLDER_RE = re.compile(
    re.escape(markdown.util.STX) + r"wzxhzdk:(\d+)" + re.escape(markdown.util.ETX)
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


class Page(StructureItem):
    def __init__(self, title: str | None, file: File, config: MkDocsConfig) -> None:
        file.page = self
        self.file = file
        if title is not None:
            self.title = title

        # Navigation attributes
        self.children = None
        self.previous_page = None
        self.next_page = None
        self.active = False

        self.update_date: str = get_build_date()

        self._set_canonical_url(config.get("site_url", None))
        self._set_edit_url(
            config.get("repo_url", None),
            config.get("edit_uri"),
            config.get("edit_uri_template"),
        )

        # Placeholders to be filled in later in the build process.
        self.markdown = None
        self._title_from_render: str | None = None
        self.content = None
        self.toc = []  # type: ignore
        self.meta = {}

    def __eq__(self, other) -> bool:
        return (
            isinstance(other, self.__class__)
            and self.title == other.title
            and self.file == other.file
        )

    def __repr__(self):
        name = self.__class__.__name__
        title = f"{self.title!r}" if self.title is not None else "[blank]"
        url = self.abs_url or self.file.url
        return f"{name}(title={title}, url={url!r})"

    markdown: str | None
    """The original Markdown content from the file."""

    content: str | None
    """The rendered Markdown as HTML, this is the contents of the documentation.

    Populated after `.render()`."""

    toc: TableOfContents
    """An iterable object representing the Table of contents for a page. Each item in
    the `toc` is an [`AnchorLink`][mkdocs.structure.toc.AnchorLink]."""

    meta: MutableMapping[str, Any]
    """A mapping of the metadata included at the top of the markdown page."""

    @property
    def content_title(self) -> str | None:
        """
        The title of the page extracted from the first `<h1>` heading in the page content.

        This is `None` until the page has been rendered. Unlike `title`,
        this does not fall back to any other source — it reflects exactly
        the `<h1>` text from the rendered Markdown, with HTML tags stripped
        and entities unescaped. It is useful for plugins that need the raw
        heading text as it appears in the page body.
        """
        return self._title_from_render

    @property
    def url(self) -> str:
        """The URL of the page relative to the MkDocs `site_dir`."""
        url = self.file.url
        if url in (".", "./"):
            return ""
        return url

    file: File
    """The documentation [`File`][mkdocs.structure.files.File] that the page is being rendered from."""

    abs_url: str | None
    """The absolute URL of the page from the server root as determined by the value
    assigned to the [site_url][] configuration setting. The value includes any
    subdirectory included in the `site_url`, but not the domain. [base_url][] should
    not be used with this variable."""

    canonical_url: str | None
    """The full, canonical URL to the current page as determined by the value assigned
    to the [site_url][] configuration setting. The value includes the domain and any
    subdirectory included in the `site_url`. [base_url][] should not be used with this
    variable."""

    @property
    def active(self) -> bool:
        """When `True`, indicates that this page is the currently viewed page. Defaults to `False`."""
        return self.__active

    @active.setter
    def active(self, value: bool):
        """Set active status of page and ancestors."""
        self.__active = bool(value)
        if self.parent is not None:
            self.parent.active = bool(value)

    @property
    def is_index(self) -> bool:
        return self.file.name == "index"

    edit_url: str | None
    """The full URL to the source page in the source repository. Typically used to
    provide a link to edit the source page. [base_url][] should not be used with this
    variable."""

    @property
    def is_homepage(self) -> bool:
        """Evaluates to `True` for the homepage of the site and `False` for all other pages."""
        # Only `index.md` at the root of `docs_dir` has this URL, even when
        # `nav` puts it inside a section.
        return self.is_index and self.file.url in (".", "./", "index.html")

    previous_page: Page | None
    """The [page][mkdocs.structure.pages.Page] object for the previous page or `None`.
    The value will be `None` if the current page is the first item in the site navigation
    or if the current page is not included in the navigation at all."""

    next_page: Page | None
    """The [page][mkdocs.structure.pages.Page] object for the next page or `None`.
    The value will be `None` if the current page is the last item in the site navigation
    or if the current page is not included in the navigation at all."""

    children: None = None
    """Pages do not contain children and the attribute is always `None`."""

    is_section: bool = False
    """Indicates that the navigation object is a "section" object. Always `False` for page objects."""

    is_page: bool = True
    """Indicates that the navigation object is a "page" object. Always `True` for page objects."""

    is_link: bool = False
    """Indicates that the navigation object is a "link" object. Always `False` for page objects."""

    def _set_canonical_url(self, base: str | None) -> None:
        if base:
            if not base.endswith("/"):
                base += "/"
            self.canonical_url = canonical_url = urljoin(base, self.url)
            self.abs_url = urlsplit(canonical_url).path
        else:
            self.canonical_url = None
            self.abs_url = None

    def _set_edit_url(
        self,
        repo_url: str | None,
        edit_uri: str | None = None,
        edit_uri_template: str | None = None,
    ) -> None:
        if not edit_uri_template and not edit_uri:
            self.edit_url = None
            return
        src_uri = self.file.edit_uri
        if src_uri is None:
            self.edit_url = None
            return

        if edit_uri_template:
            noext = posixpath.splitext(src_uri)[0]
            file_edit_uri = edit_uri_template.format(path=src_uri, path_noext=noext)
        else:
            assert edit_uri is not None and edit_uri.endswith("/")
            file_edit_uri = edit_uri + src_uri

        if repo_url:
            # Ensure urljoin behavior is correct
            if not file_edit_uri.startswith(("?", "#")) and not repo_url.endswith("/"):
                repo_url += "/"
        else:
            try:
                parsed_url = urlsplit(file_edit_uri)
                if not parsed_url.scheme or not parsed_url.netloc:
                    log.warning(
                        f"edit_uri: {file_edit_uri!r} is not a valid URL, it should include the http:// (scheme)"
                    )
            except ValueError as e:
                log.warning(f"edit_uri: {file_edit_uri!r} is not a valid URL: {e}")

        self.edit_url = urljoin(repo_url or "", file_edit_uri)

    def read_source(self, config: MkDocsConfig) -> None:
        source = config.plugins.on_page_read_source(page=self, config=config)
        if source is None:
            try:
                source = self.file.content_string
            except OSError:
                log.error(f"File not found: {self.file.src_path}")
                raise
            except ValueError:
                log.error(f"Encoding error reading file: {self.file.src_path}")
                raise

        self.markdown, self.meta = meta.get_data(source)

    def _set_title(self) -> None:
        warnings.warn(
            "_set_title is no longer used in MkDocs and will be removed soon.",
            DeprecationWarning,
        )

    @weak_property
    def title(self) -> str | None:  # type: ignore[override]
        """
        Returns the title for the current page.

        Before calling `read_source()`, this value is empty. It can also be updated by `render()`.

        Checks these in order and uses the first that returns a valid title:

        - value provided on init (passed in from config)
        - value of metadata 'title'
        - content of the first H1 in Markdown content
        - convert filename to title
        """
        if self.markdown is None:
            return None

        if "title" in self.meta:
            return self.meta["title"]

        if self._title_from_render:
            return self._title_from_render
        elif (
            self.content is None
        ):  # Preserve legacy behavior only for edge cases in plugins.
            title_from_md = get_markdown_title(self.markdown)
            if title_from_md is not None:
                return title_from_md

        if self.is_homepage:
            return "Home"

        title = self.file.name.replace("-", " ").replace("_", " ")
        # Capitalize if the filename was all lowercase, otherwise leave it as-is.
        if title.lower() == title:
            title = title.capitalize()
        return title

    def render(self, config: MkDocsConfig, files: Files) -> None:
        """Convert the Markdown source file to HTML as per the config."""
        if self.markdown is None:
            raise RuntimeError("`markdown` field hasn't been set (via `read_source`)")

        from mkdocs.structure import disk_cache, prerender, render_cache

        cache = render_cache.active
        if cache is not None:
            cache.render(self, config, files, lambda f: self._convert(config, f))
            return
        disk = disk_cache.active
        context = disk.context(config) if disk is not None else None
        if disk is None or context is None:
            # A conversion by another process of this build, or else here.
            if prerender.active is None or not prerender.active.render(
                self, config, files
            ):
                self._convert(config, files)
            return
        # The same, with conversions kept on disk between builds. The other
        # processes only convert pages that changed since the previous build.
        entry = None
        if prerender.active is not None:
            entry = prerender.active.entry(self, config, files)
            if entry is not None and not prerender.active.kept(self, context):
                disk.put(self, context, entry)
        if entry is None:
            entry = disk.get(self, files, context)
        if entry is not None:
            # Nothing else holds the entry: the page can take its values.
            render_cache.apply_entry(self, entry, files, shared=False)
        else:
            entry = render_cache.record_conversion(
                self, files, lambda f: self._convert(config, f)
            )
            disk.put(self, context, entry)

    def _convert(self, config: MkDocsConfig, files: Files) -> None:
        assert self.markdown is not None
        md = markdown.Markdown(
            extensions=config["markdown_extensions"],
            extension_configs=config["mdx_configs"] or {},
        )

        raw_html_ext = _RawHTMLPreprocessor()
        raw_html_ext._register(md)

        _AlertsTreeprocessor()._register(md)

        extract_anchors_ext = _ExtractAnchorsTreeprocessor(self.file, files, config)
        extract_anchors_ext._register(md)

        relative_path_ext = _RelativePathTreeprocessor(self.file, files, config)
        relative_path_ext._register(md)

        _RawHTMLLinksPostprocessor(self.file, files)._register(md)

        extract_title_ext = _ExtractTitleTreeprocessor()
        extract_title_ext._register(md)

        self.content = md.convert(self.markdown)
        self._toc_tokens = getattr(md, "toc_tokens", [])
        self.toc = get_toc(self._toc_tokens)
        self._title_from_render = extract_title_ext.title
        self.present_anchor_ids = (
            extract_anchors_ext.present_anchor_ids | raw_html_ext.present_anchor_ids
        )
        if config.validation.links.anchors > logging.DEBUG:
            self.links_to_anchors = relative_path_ext.links_to_anchors

    present_anchor_ids: set[str] | None = None
    """Anchor IDs that this page contains (can be linked to in this page)."""

    links_to_anchors: dict[File, dict[str, str]] | None = None
    """Links to anchors in other files that this page contains.

    The structure is: `{file_that_is_linked_to: {'anchor': 'original_link/to/some_file.md#anchor'}}`.
    Populated after `.render()`. Populated only if `validation: {anchors: info}` (or greater) is set.
    """

    def validate_anchor_links(self, *, files: Files, log_level: int) -> None:
        if not self.links_to_anchors:
            return
        for to_file, links in self.links_to_anchors.items():
            for anchor, original_link in links.items():
                page = to_file.page
                if page is None:
                    continue
                if page.present_anchor_ids is None:  # Page was somehow not rendered.
                    continue
                # A fragment directive such as a text fragment (`#:~:text=foo`
                # or `#section:~:text=foo`) is read by the browser, not matched
                # against an element ID. Only the part before it is an anchor.
                anchor = anchor.partition(":~:")[0]
                if not anchor or anchor in page.present_anchor_ids:
                    continue
                context = ""
                case_matches = sorted(
                    a for a in page.present_anchor_ids if a.lower() == anchor.lower()
                )
                if case_matches:
                    suggestion = ", ".join(f"'#{a}'" for a in case_matches)
                    context = f" Note: anchor comparison is case-sensitive; did you mean {suggestion}?"
                if to_file == self.file:
                    problem = "there is no such anchor on this page"
                    if not context and anchor.startswith("fnref:"):
                        context = (
                            " This seems to be a footnote that is never referenced."
                        )
                else:
                    problem = f"the doc '{to_file.src_uri}' does not contain an anchor '#{anchor}'"
                log.log(
                    log_level,
                    f"Doc file '{self.file.src_uri}' contains a link '{original_link}', but {problem}.{context}",
                )


_ALERT_RE = re.compile(
    r"\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\][ \t]*(?:\n|$)", re.IGNORECASE
)


class _AlertsTreeprocessor(markdown.treeprocessors.Treeprocessor):
    """
    Turn GitHub-style alerts into admonitions.

    A blockquote whose first line is `[!NOTE]`, `[!TIP]`, `[!IMPORTANT]`,
    `[!WARNING]` or `[!CAUTION]` becomes the same HTML as the `admonition`
    extension produces, which themes already style.
    """

    def run(self, root: etree.Element) -> None:
        quotes = [
            (parent, child)
            for parent in root.iter()
            for child in parent
            if child.tag == "blockquote"
        ]
        for parent, quote in quotes:
            self._convert(parent, quote)

    @staticmethod
    def _marker(element: etree.Element) -> re.Match[str] | None:
        if element.tag != "p" or not element.text:
            return None
        return _ALERT_RE.match(element.text)

    def _convert(self, parent: etree.Element, quote: etree.Element) -> None:
        if not len(quote) or not self._marker(quote[0]):
            return
        # Python-Markdown merges blockquotes that are only separated by a blank
        # line, so split them again at each alert marker.
        segments: list[list[etree.Element]] = []
        for child in quote:
            if self._marker(child):
                segments.append([])
            segments[-1].append(child)

        index = list(parent).index(quote)
        parent.remove(quote)
        boxes = []
        for segment in segments:
            first = segment[0]
            match = self._marker(first)
            assert match is not None and first.text is not None
            kind = match[1].lower()
            box = etree.Element("div", {"class": f"admonition {kind}"})
            title = etree.SubElement(box, "p", {"class": "admonition-title"})
            title.text = kind.title()
            first.text = first.text[match.end() :]
            if first.text or len(first):
                box.append(first)
            box.extend(segment[1:])
            boxes.append(box)
        for offset, box in enumerate(boxes):
            parent.insert(index + offset, box)
        boxes[-1].tail = quote.tail

    def _register(self, md: markdown.Markdown) -> None:
        # After extensions that handle these alerts themselves (such as Sumi's
        # callouts, at 25), before inline Markdown (at 20).
        md.treeprocessors.register(self, "mkdocs_alerts", priority=22)


class _ExtractAnchorsTreeprocessor(markdown.treeprocessors.Treeprocessor):
    def __init__(self, file: File, files: Files, config: MkDocsConfig) -> None:
        self.present_anchor_ids: set[str] = set()

    def run(self, root: etree.Element) -> None:
        add = self.present_anchor_ids.add
        for element in root.iter():
            if anchor := element.get("id"):
                add(anchor)
            if element.tag == "a":
                if anchor := element.get("name"):
                    add(anchor)

    def _register(self, md: markdown.Markdown) -> None:
        md.treeprocessors.register(
            self, "mkdocs_extract_anchors", priority=-1
        )  # Run after extensions have added their final IDs.


def _is_external_url(url: str) -> bool:
    """Whether a link goes to another site: `https://…`, `http://…` or `//…`."""
    try:
        scheme, netloc, *_ = urlsplit(url)
    except ValueError:
        return False
    return bool(netloc) and scheme.lower() in ("", "http", "https")


class _RelativePathTreeprocessor(markdown.treeprocessors.Treeprocessor):
    def __init__(self, file: File, files: Files, config: MkDocsConfig) -> None:
        self.file = file
        self.files = files
        self.config = config
        self.links_to_anchors: dict[File, dict[str, str]] = {}

    def run(self, root: etree.Element) -> etree.Element:
        """
        Update urls on anchors and images to make them relative.

        Iterates through the full document tree looking for specific
        tags and then makes them relative based on the site navigation
        """
        for element in root.iter():
            if element.tag == "a":
                key = "href"
            elif element.tag == "img":
                key = "src"
            else:
                continue

            url = element.get(key)
            assert url is not None
            new_url = self.path_to_url(url)
            element.set(key, new_url)
            if key == "href" and _is_external_url(url):
                rel = element.get("rel", "").split()
                if "external" not in rel:
                    element.set("rel", " ".join([*rel, "external"]))

        return root

    @classmethod
    def _target_uri(cls, src_path: str, dest_path: str) -> str:
        return posixpath.normpath(
            posixpath.join(posixpath.dirname(src_path), dest_path).lstrip("/")
        )

    @classmethod
    def _possible_target_uris(
        cls,
        file: File,
        path: str,
        use_directory_urls: bool,
        suggest_absolute: bool = False,
    ) -> Iterator[str]:
        """First yields the resolved file uri for the link, then proceeds to yield guesses for possible mistakes."""
        target_uri = cls._target_uri(file.src_uri, path)
        yield target_uri

        if posixpath.normpath(path) == ".":
            # Explicitly link to current file.
            yield file.src_uri
            return
        tried = {target_uri}

        prefixes = [target_uri, cls._target_uri(file.url, path)]
        if prefixes[0] == prefixes[1]:
            prefixes.pop()

        suffixes: list[Callable[[str], str]] = []
        if use_directory_urls:
            suffixes.append(lambda p: p)
        if not posixpath.splitext(target_uri)[-1]:
            suffixes.append(lambda p: posixpath.join(p, "index.md"))
            suffixes.append(lambda p: posixpath.join(p, "README.md"))
        if (
            not target_uri.endswith(".")
            and not path.endswith(".md")
            and (use_directory_urls or not path.endswith("/"))
        ):
            suffixes.append(lambda p: p.removesuffix(".html") + ".md")

        for pref in prefixes:
            for suf in suffixes:
                guess = posixpath.normpath(suf(pref))
                if guess not in tried and not guess.startswith("../"):
                    yield guess
                    tried.add(guess)

    def path_to_url(self, url: str) -> str:
        try:
            scheme, netloc, path, query, anchor = urlsplit(url)
        except ValueError as e:
            # The URL parser raised on a malformed link target — for example
            # `[click here](http://[::1)`. Per mkdocs#3939, a single bad
            # link should not crash the entire build. Log a warning that
            # mentions the file and the offending URL, then leave the link
            # text untouched in the rendered HTML so the rest of the page
            # still builds.
            log.warning(
                f"Doc file '{self.file.src_uri}' contains an invalid URL '{url}': {e}. "
                "The link is being left unchanged."
            )
            return url

        absolute_link = None
        warning_level, warning = 0, ""

        # Ignore URLs unless they are a relative link to a source file.
        if scheme or netloc:  # External link.
            return url
        elif url.startswith(("/", "\\")):  # Absolute link.
            absolute_link = self.config.validation.links.absolute_links
            if absolute_link is not _AbsoluteLinksValidationValue.RELATIVE_TO_DOCS:
                warning_level = absolute_link
                warning = f"Doc file '{self.file.src_uri}' contains an absolute link '{url}', it was left as is."
        elif (
            AMP_SUBSTITUTE in url
        ):  # AMP_SUBSTITUTE is used internally by Markdown only for email.
            return url
        elif not path:  # Self-link containing only query or anchor.
            if anchor:
                # Register that the page links to itself with an anchor.
                self.links_to_anchors.setdefault(self.file, {}).setdefault(anchor, url)
            return url

        path = urlunquote(path)
        # Determine the filepath of the target.
        possible_target_uris = self._possible_target_uris(
            self.file, path, self.config.use_directory_urls
        )

        if warning:
            # For absolute path (already has a warning), the primary lookup path should be preserved as a tip option.
            target_uri = url
            target_file = None
        else:
            # Validate that the target exists in files collection.
            target_uri = next(possible_target_uris)
            target_file = self.files.get_file_from_path(target_uri)

        if target_file is None and not warning:
            # Primary lookup path had no match, definitely produce a warning, just choose which one.
            if not posixpath.splitext(path)[-1] and absolute_link is None:
                # No '.' in the last part of a path indicates path does not point to a file.
                warning_level = self.config.validation.links.unrecognized_links
                warning = (
                    f"Doc file '{self.file.src_uri}' contains an unrecognized relative link '{url}', "
                    f"it was left as is."
                )
            else:
                target = f" '{target_uri}'" if target_uri != url.lstrip("/") else ""
                warning_level = self.config.validation.links.not_found
                warning = (
                    f"Doc file '{self.file.src_uri}' contains a link '{url}', "
                    f"but the target{target} is not found among documentation files."
                )

        if warning:
            if self.file.inclusion.is_excluded():
                warning_level = min(logging.INFO, warning_level)

            # There was no match, so try to guess what other file could've been intended.
            if warning_level > logging.DEBUG:
                suggest_url = ""
                for path in possible_target_uris:
                    if self.files.get_file_from_path(path) is not None:
                        if anchor and path == self.file.src_uri:
                            path = ""
                        elif (
                            absolute_link
                            is _AbsoluteLinksValidationValue.RELATIVE_TO_DOCS
                        ):
                            path = "/" + path
                        else:
                            path = utils.get_relative_url(path, self.file.src_uri)
                        suggest_url = urlunsplit(("", "", path, query, anchor))
                        break
                else:
                    if "@" in url and "." in url and "/" not in url:
                        suggest_url = f"mailto:{url}"
                if suggest_url:
                    warning += f" Did you mean '{suggest_url}'?"
            log.log(warning_level, warning)
            return url

        assert target_uri is not None
        assert target_file is not None

        if anchor:
            # Register that this page links to the target file with an anchor.
            self.links_to_anchors.setdefault(target_file, {}).setdefault(anchor, url)

        if target_file.inclusion.is_excluded():
            if self.file.inclusion.is_excluded():
                warning_level = logging.DEBUG
            elif target_file.inclusion is InclusionLevel.DRAFT:
                warning_level = min(
                    logging.INFO, self.config.validation.links.not_found
                )
            else:
                warning_level = self.config.validation.links.not_found
            warning = (
                f"Doc file '{self.file.src_uri}' contains a link to "
                f"'{target_uri}' which is excluded from the built site."
            )
            log.log(warning_level, warning)
        path = utils.get_relative_url(target_file.url, self.file.url)
        return urlunsplit(("", "", path, query, anchor))

    def _register(self, md: markdown.Markdown) -> None:
        md.treeprocessors.register(self, "relpath", 0)


# Only standard elements: custom ones such as `<swagger-ui src="…">` belong to
# plugins, which resolve their URLs themselves.
_URL_TAGS = frozenset(
    "a area audio embed iframe img link script source track video".split()
)
# An attribute name can't contain `<`: otherwise each unclosed `<a ` that follows
# is read as an attribute, and a block of them takes quadratic time.
_START_TAG_RE = re.compile(
    r"""<(?P<tag>[a-zA-Z][^\s/>]*)(?:\s+[^\s"'>/=<]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*\s*/?>"""
)
_URL_ATTR_RE = re.compile(
    r"""(?P<before>\s(?:href|src)\s*=\s*)(?:"(?P<dq>[^"]*)"|'(?P<sq>[^']*)')""",
    re.IGNORECASE,
)


class _RawHTMLLinksPostprocessor(markdown.postprocessors.Postprocessor):
    """
    Fix relative `href` and `src` URLs in raw HTML, the way Markdown links are fixed.

    A URL is only changed on standard elements, when it points to a documentation
    file relative to the Markdown file, and doesn't already work from the built page. So an `img` in
    `sec/page.md` with `src="img/a.png"` works with `use_directory_urls`, and HTML
    written for the built site stays as it is.
    """

    def __init__(self, file: File, files: Files) -> None:
        super().__init__()
        self.file = file
        self.files = files
        # The stash blocks this has fixed so far, by position. The `toc` extension
        # runs every postprocessor once per heading, and extensions such as
        # mkdocstrings convert Markdown again on the same instance, so `run` is
        # called thousands of times per page: each call must only fix new blocks.
        self._done: list[object] = []
        self._done_for: list[str | etree.Element] | None = None

    def run(self, text: str) -> str:
        blocks = self.md.htmlStash.rawHtmlBlocks
        done = self._done
        if blocks is not self._done_for:  # `Markdown.reset()` starts a new list.
            self._done_for = blocks
            done.clear()
        n = len(blocks)
        if len(done) > n:
            del done[n:]
        # Start at the first block that changed since the last call. Blocks are
        # only ever appended, but look at each one cheaply in case a plugin swapped one.
        start = 0
        for start in range(len(done)):
            if blocks[start] is not done[start]:
                del done[start:]
                break
        else:
            start = len(done)
        for i in range(start, n):
            html = blocks[i]
            if isinstance(html, str) and ("href" in html or "src" in html):
                html = blocks[i] = _START_TAG_RE.sub(self._fix_tag, html)
            done.append(html)
        return text

    def _fix_tag(self, m: re.Match[str]) -> str:
        if m.group("tag").lower() not in _URL_TAGS:
            return m.group()
        return _URL_ATTR_RE.sub(self._fix_attr, m.group())

    def _fix_attr(self, m: re.Match[str]) -> str:
        quote = '"' if m.group("dq") is not None else "'"
        value = m.group("dq") if quote == '"' else m.group("sq")
        url = html_unescape(value)
        new_url = self._fix_url(url)
        if new_url is None or new_url == url:
            return m.group()
        return f"{m.group('before')}{quote}{html_escape(new_url)}{quote}"

    def _fix_url(self, url: str) -> str | None:
        if AMP_SUBSTITUTE in url:
            return None
        try:
            scheme, netloc, path, query, anchor = urlsplit(url)
        except ValueError:
            return None
        if scheme or netloc or not path or path.startswith(("/", "\\")):
            return None
        path = urlunquote(path)
        get = self.files.get_file_from_path
        target_file = get(
            _RelativePathTreeprocessor._target_uri(self.file.src_uri, path)
        )
        if target_file is None or target_file.inclusion.is_excluded():
            return None
        if not target_file.is_documentation_page():
            built_uri = posixpath.normpath(
                posixpath.join(posixpath.dirname(self.file.dest_uri), path)
            )
            if get(built_uri) is not None:
                # Already works from the built page.
                return None
        new_path = utils.get_relative_url(target_file.url, self.file.url)
        return urlunsplit(("", "", new_path, query, anchor))

    def _register(self, md: markdown.Markdown) -> None:
        self.md = md
        md.postprocessors.register(
            self, "mkdocs_raw_html_links", priority=31
        )  # Right before 'raw_html'.


class _RawHTMLPreprocessor(markdown.preprocessors.Preprocessor):
    def __init__(self) -> None:
        super().__init__()
        self.present_anchor_ids: set[str] = set()

    def run(self, lines: list[str]) -> list[str]:
        parser = _HTMLHandler()
        try:
            parser.feed("\n".join(lines))
            parser.close()
        except (AssertionError, RuntimeError):
            # Python's html.parser can throw AssertionError on edge-case
            # markup such as "<<>>" (Python 3.13+ regression).
            # RuntimeError is raised when the parser encounters deeply
            # nested or otherwise problematic input.
            pass
        self.present_anchor_ids = parser.present_anchor_ids
        return lines

    def _register(self, md: markdown.Markdown) -> None:
        md.preprocessors.register(
            self,
            "mkdocs_raw_html",
            priority=21,  # Right before 'html_block'.
        )


class _HTMLHandler(markdown.htmlparser.htmlparser.HTMLParser):  # type: ignore[name-defined]
    def __init__(self) -> None:
        super().__init__()
        self.present_anchor_ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: Sequence[tuple[str, str]]) -> None:
        for k, v in attrs:
            if k == "id" or (k == "name" and tag == "a"):
                self.present_anchor_ids.add(v)
        return super().handle_starttag(tag, attrs)


class _ExtractTitleTreeprocessor(markdown.treeprocessors.Treeprocessor):
    title: str | None = None
    md: markdown.Markdown

    def run(self, root: etree.Element) -> etree.Element:
        for el in root:
            if self._is_html_comment(el):
                # Such as a license header above the first heading.
                continue
            if el.tag == "h1":
                self.title = get_heading_text(el, self.md)
            break
        return root

    def _is_html_comment(self, el: etree.Element) -> bool:
        """Whether `el` only holds raw HTML that is nothing but comments."""
        if el.tag != "p" or len(el) or not el.text:
            return False
        m = _HTML_PLACEHOLDER_RE.fullmatch(el.text.strip())
        if not m:
            return False
        try:
            html = self.md.htmlStash.rawHtmlBlocks[int(m.group(1))]
        except IndexError:
            return False
        return isinstance(html, str) and not _HTML_COMMENT_RE.sub("", html).strip()

    def _register(self, md: markdown.Markdown) -> None:
        self.md = md
        md.treeprocessors.register(
            self, "mkdocs_extract_title", priority=1
        )  # Close to the end.


class _AbsoluteLinksValidationValue(enum.IntEnum):
    RELATIVE_TO_DOCS = -1
