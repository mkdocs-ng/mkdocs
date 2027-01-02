"""
Keep Markdown conversions between builds, in a directory next to the config file.

`mkdocs build` converts every page from Markdown to HTML, although since the
previous build usually only a few of them changed. `mkdocs serve` already reuses
conversions between its rebuilds (see `render_cache`); this keeps the same
results in `.cache/mkdocs`, so that the next `mkdocs build`, or the first build
of the next `mkdocs serve`, only converts the pages that changed.

The rule for what can be reused is the one of `render_cache`: every Markdown
extension must be known to depend only on the Markdown and its config. A page's
conversion is then reused when nothing it depends on changed: its Markdown
(after the `on_page_markdown` events), its path and URL, the extensions and
their config, and the files its links point to. Plugin events run for every
page as usual, and the log messages of a conversion are logged again when it is
reused, so the built site and the warnings are the same.

What `mkdocs serve` doesn't have to think of, as it is one process: the code
that converts. An entry is also only reused with the same Python, the same
installed packages (by name and version), the same source of any extension or
function of the config that isn't an installed package, and the same logging
levels (a message that wasn't logged can't be logged again).

Entries are compressed JSON, one file per page, and a file that can't be read
as one is ignored: nothing from the cache directory is run.
"""

from __future__ import annotations

import collections.abc
import contextlib
import enum
import functools
import hashlib
import importlib.util
import inspect
import json
import logging
import os
import re
import sys
import sysconfig
import time
import zlib
from typing import TYPE_CHECKING, Any

import markdown.util

import mkdocs
from mkdocs.structure import render_cache
from mkdocs.structure.render_cache import _Entry, _Unstable

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from mkdocs.config.defaults import MkDocsConfig
    from mkdocs.structure.files import File, Files
    from mkdocs.structure.pages import Page

log = logging.getLogger(__name__)

FORMAT = 1
"""Changes when entries are written differently: older ones are then ignored."""

DIR = os.path.join(".cache", "mkdocs")
"""Where the entries are kept, relative to the directory of the config file."""

MIN_PAGES = 64
"""Below this many pages, converting them all takes less than a moment."""

MAX_AGE = 30 * 24 * 3600
"""An entry that no build used for this many seconds is removed."""

_DAY = 24 * 3600
# An entry that takes more bytes than this isn't read.
_MAX_ENTRY = 256 * 1024 * 1024
# More files than this to read before a build: not worth it.
_MAX_SOURCE_FILES = 20_000

active: DiskCache | None = None
"""The cache of the `mkdocs build` or `mkdocs serve` in progress, if it uses one."""

_SCALARS = (str, int, float, bool, type(None), bytes)


def _plain(value: Any) -> bool:
    """Whether JSON gives back exactly this value."""
    kind = type(value)
    if kind in (str, int, bool, type(None)):
        return True
    if kind is list:
        return all(_plain(v) for v in value)
    if kind is dict:
        return all(type(k) is str and _plain(v) for k, v in value.items())
    return False


def _named(value: Any, modules: set[str]) -> tuple[str, str, str]:
    """A function or class by its name, if that name is how to find it again."""
    module = getattr(value, "__module__", None)
    qualname = getattr(value, "__qualname__", None)
    if not isinstance(module, str) or not isinstance(qualname, str) or "<" in qualname:
        raise _Unstable(repr(value))
    found: Any = sys.modules.get(module)
    for part in qualname.split("."):
        found = getattr(found, part, None)
    if found is not value:
        raise _Unstable(repr(value))
    modules.add(module)
    return ("named", module, qualname)


_PLAIN_BASES: tuple[Any, ...] = (str, int, float, bytes)


def _persistent(value: Any, modules: set[str]) -> Any:
    """
    A description of a config value that is the same in another process exactly
    when the value is. The modules of its functions and classes are added to
    `modules`. Raises `_Unstable` for a value that has no such description.
    """
    kind = type(value)
    if kind in _SCALARS:
        return value
    if isinstance(value, enum.Enum):
        return ("enum", _named(kind, modules), value.name)
    for base in _PLAIN_BASES:
        if isinstance(value, base):
            return ("subclass", _named(kind, modules), base(value))
    if isinstance(value, (list, tuple)):
        return [_persistent(v, modules) for v in value]
    if isinstance(value, (set, frozenset)):
        return ("set", sorted(repr(_persistent(v, modules)) for v in value))
    if isinstance(value, collections.abc.Mapping):
        items = [
            (repr(_persistent(k, modules)), _persistent(v, modules))
            for k, v in value.items()
        ]
        return ("dict", sorted(items, key=lambda item: item[0]))
    if isinstance(value, functools.partial):
        return (
            "partial",
            _persistent(value.func, modules),
            _persistent(value.args, modules),
            _persistent(value.keywords, modules),
        )
    if isinstance(value, re.Pattern):
        return ("re", value.pattern, value.flags)
    if inspect.isfunction(value) or inspect.isbuiltin(value) or inspect.isclass(value):
        return _named(value, modules)
    raise _Unstable(kind.__qualname__)


def _hash_files(digest: Any, paths: list[tuple[str, str]]) -> None:
    """Add the names and the content of files to a digest."""
    if len(paths) > _MAX_SOURCE_FILES:
        raise _Unstable(f"{len(paths)} files to read")
    for name, path in sorted(paths):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise _Unstable(str(e))
        digest.update(f"{name}\0{len(data)}\0".encode())
        digest.update(data)


def _tree(root: str, suffix: str) -> list[tuple[str, str]]:
    paths = []
    for base, dirs, names in os.walk(root, followlinks=True):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            if name.endswith(suffix):
                path = os.path.join(base, name)
                paths.append((os.path.relpath(path, root).replace(os.sep, "/"), path))
    return paths


@functools.cache
def _stdlib_dirs() -> tuple[str, ...]:
    dirs = {sysconfig.get_path(name) for name in ("stdlib", "platstdlib")}
    return tuple(os.path.normcase(os.path.realpath(d)) + os.sep for d in dirs if d)


def _is_installed(path: str) -> bool:
    """Whether a module's file is part of Python or of an installed package."""
    real = os.path.normcase(os.path.realpath(path))
    parts = real.split(os.sep)
    if "site-packages" in parts or "dist-packages" in parts:
        return True
    return (real + os.sep).startswith(_stdlib_dirs())


def _source(top: str) -> str | None:
    """
    A digest of the source of a top-level module or package, or None when it is
    part of Python or of an installed package, whose version tells its source.
    """
    try:
        spec = importlib.util.find_spec(top)
    except (ImportError, ValueError):
        spec = None
    if spec is None:
        raise _Unstable(f"module '{top}' not found")
    if spec.submodule_search_locations is not None:
        roots = [os.path.abspath(d) for d in spec.submodule_search_locations]
        if not roots or all(_is_installed(d) for d in roots):
            return None
        paths = [
            (f"{i}/{name}", path)
            for i, root in enumerate(roots)
            for name, path in _tree(root, ".py")
        ]
    elif spec.origin and spec.has_location:
        if _is_installed(spec.origin):
            return None
        paths = [(os.path.basename(spec.origin), spec.origin)]
    else:
        return None  # Built into the interpreter.
    digest = hashlib.sha256()
    _hash_files(digest, paths)
    return digest.hexdigest()


def _installed() -> list[str]:
    """The installed packages, by the names of their metadata directories."""
    found: set[str] = set()
    for path in sys.path:
        try:
            names = os.listdir(path or ".")
        except OSError:
            continue
        found.update(n for n in names if n.endswith((".dist-info", ".egg-info")))
    return sorted(found)


def _values_of(config: Any, key: str) -> Iterator[Any]:
    if isinstance(config, collections.abc.Mapping):
        for k, v in config.items():
            if k == key:
                yield v
            else:
                yield from _values_of(v, key)
    elif isinstance(config, (list, tuple)):
        for v in config:
            yield from _values_of(v, key)


def _other_inputs(config: MkDocsConfig, names: list[str]) -> list[Any]:
    """What the extensions on `SAFE_EXTENSIONS` read besides the Markdown and config."""
    inputs: list[Any] = []
    if "pymdownx.pathconverter" in names:
        # It makes paths relative to the current directory.
        inputs.append(("cwd", os.getcwd()))
    # `material.extensions.emoji` puts the SVG files of these directories in pages.
    for dirs in _values_of(config.mdx_configs or {}, "custom_icons"):
        for d in dirs if isinstance(dirs, (list, tuple)) else [dirs]:
            if not isinstance(d, str):
                continue
            digest = hashlib.sha256()
            _hash_files(digest, _tree(d, ".svg"))
            inputs.append(("icons", d, digest.hexdigest()))
    return inputs


def _extension_module(ext: str) -> str:
    """The module that Python-Markdown loads an extension from."""
    name = ext.partition(":")[0]
    if "." not in name:
        # A short name, such as `toc`, is an entry point.
        installed = getattr(markdown.util, "get_installed_extensions", None)
        for entry_point in installed() if installed is not None else ():
            if entry_point.name == name:
                return entry_point.value.partition(":")[0]
    return name


def _logging_levels() -> list[tuple[str, int]]:
    from mkdocs.structure import prerender

    return sorted(prerender._logger_levels().items())


def persistent_context(config: MkDocsConfig) -> str | None:
    """
    What the conversion of every page depends on, besides its Markdown, its URL
    and the files its links point to, in a form that holds for other processes;
    or None if that isn't known.
    """
    if not all(render_cache._is_cacheable(ext) for ext in config.markdown_extensions):
        return None
    modules = {"mkdocs", "markdown"}
    names: list[str] = []
    try:
        for ext in config.markdown_extensions:
            if not isinstance(ext, str):
                raise _Unstable("an extension that isn't named in the config")
            module = _extension_module(ext)
            names += [ext, module]
            modules.add(module)
        parts = [
            FORMAT,
            mkdocs.__version__,
            sys.implementation.name,
            list(sys.version_info),
            names,
            _persistent(config.mdx_configs or {}, modules),
            config.use_directory_urls,
            _persistent(dict(config.validation), modules),
            _logging_levels(),
            logging.root.manager.disable,
            _other_inputs(config, names),
            _installed(),
        ]
        for top in sorted({name.partition(".")[0] for name in modules}):
            parts.append((top, _source(top)))
    except _Unstable as e:
        log.debug(f"Not keeping conversions between builds: {e}")
        return None
    return hashlib.sha256(repr(parts).encode("utf-8", "backslashreplace")).hexdigest()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _encode_log(record: logging.LogRecord) -> list[Any]:
    exc_text = record.exc_text
    if record.exc_info and not exc_text:
        exc_text = logging.Formatter().formatException(record.exc_info)
    return [
        record.name,
        record.levelno,
        record.pathname,
        record.lineno,
        record.getMessage(),
        record.funcName,
        exc_text or None,
    ]


def _decode_log(item: list[Any]) -> logging.LogRecord:
    name, level, pathname, lineno, message, func, exc_text = item
    if not (
        type(name) is str
        and type(level) is int
        and type(pathname) is str
        and type(lineno) is int
        and type(message) is str
        and (func is None or type(func) is str)
        and (exc_text is None or type(exc_text) is str)
    ):
        raise ValueError("log")
    record = logging.LogRecord(name, level, pathname, lineno, message, None, None, func)
    record.exc_text = exc_text
    return record


def encode(
    key: str, source: str | None, entry: _Entry, search: Any = None
) -> bytes | None:
    """An entry as the content of its file, or None if JSON can't hold it exactly."""
    links = entry.links_to_anchors
    try:
        data = {
            "format": FORMAT,
            "key": key,
            "source": source,
            "search": (
                None
                if search is None
                else [search.text, [list(section) for section in search.sections]]
            ),
            "content": entry.content,
            "toc": entry.toc_tokens,
            "title": entry.title,
            "anchors": sorted(entry.present_anchor_ids),
            "links": (
                None
                if links is None
                else [[src_uri, anchors] for src_uri, anchors in links.items()]
            ),
            "lookups": [
                [path, None if state is None else list(state)]
                for path, state in entry.lookups.items()
            ],
        }
        # Anything else, such as a `str` subclass that a template wouldn't
        # escape, would come back from JSON as another value.
        if not (
            type(entry.content) is str
            and (entry.title is None or type(entry.title) is str)
            and _plain(entry.toc_tokens)
            and _plain(data["anchors"])
            and _plain(data["links"])
            and _plain(data["lookups"])
            and _plain(data["search"])
        ):
            return None
        data["logs"] = [_encode_log(record) for record in entry.logs]
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        return zlib.compress(text.encode("utf-8", "surrogatepass"), 1)
    except Exception:
        return None


def _str_dict(value: Any) -> dict[str, str]:
    if type(value) is not dict or not all(
        type(k) is str and type(v) is str for k, v in value.items()
    ):
        raise ValueError("dict")
    return value


class _Record:
    """What the file of a page holds."""

    def __init__(
        self, key: str, source: str | None, entry: _Entry, search: Any = None
    ) -> None:
        self.key = key
        # The digest of the source file when the entry was written.
        self.source = source
        self.entry = entry
        # What the `search` plugin takes from the HTML, if it was in use then.
        self.search = search


def _decode_search(value: Any) -> Any:
    from mkdocs.contrib.search.search_index import _PageTexts

    text, sections = value
    return _PageTexts(
        _check_str(text),
        [
            (None if id_ is None else _check_str(id_), _check_str(t))
            for id_, t in sections
        ],
    )


def decode(raw: bytes) -> _Record | None:
    """The entry that a file holds, if it is one."""
    try:
        decompress = zlib.decompressobj()
        text = decompress.decompress(raw, _MAX_ENTRY)
        if decompress.unconsumed_tail or decompress.unused_data or not decompress.eof:
            return None
        data = json.loads(text.decode("utf-8", "surrogatepass"))
        if type(data) is not dict or data.get("format") != FORMAT:
            return None
        key, source, content = data["key"], data["source"], data["content"]
        toc, title, anchors = data["toc"], data["title"], data["anchors"]
        if not (
            type(key) is str
            and (source is None or type(source) is str)
            and type(content) is str
            and type(toc) is list
            and _plain(toc)
            and (title is None or type(title) is str)
            and type(anchors) is list
            and all(type(a) is str for a in anchors)
        ):
            return None
        links = data["links"]
        if links is not None:
            links = {
                _check_str(src_uri): _str_dict(anchors) for src_uri, anchors in links
            }
        lookups: dict[str, tuple[str, str] | None] = {}
        for path, state in data["lookups"]:
            if state is not None:
                url, inclusion = state
                state = (_check_str(url), _check_str(inclusion))
            lookups[_check_str(path)] = state
        entry = _Entry(
            content=content,
            toc_tokens=toc,
            title=title,
            present_anchor_ids=set(anchors),
            links_to_anchors=links,
            logs=[_decode_log(item) for item in data["logs"]],
            lookups=lookups,
        )
        search = data["search"]
        if search is not None:
            search = _decode_search(search)
        return _Record(key, source, entry, search)
    except Exception:
        return None


def _check_str(value: Any) -> str:
    if type(value) is not str:
        raise ValueError("str")
    return value


def entry_path(pages_dir: str, context: str, file: File) -> str:
    """The file of a page's entry. There is one per page: a newer conversion replaces the older."""
    # The source file tells the translations of a page apart, which have its
    # path and URL. Relative, so that another checkout finds the same entries.
    source = file.abs_src_path or ""
    if source:
        try:
            source = os.path.relpath(source, pages_dir).replace(os.sep, "/")
        except ValueError:  # On another drive.
            pass
    name = _digest(
        f"{context}\0{source}\0{file.src_uri}\0{file.url}\0"
        f"{file.inclusion.name}".encode("utf-8", "surrogatepass")
    )
    return os.path.join(pages_dir, f"{name[:32]}.json.z")


def write_file(path: str, data: bytes) -> None:
    """Write a file so that another process reads the old content or the new one."""
    temp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(temp, "wb") as f:
            f.write(data)
        os.replace(temp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


def source_digest(file: File) -> str | None:
    """A digest of the source of a page, as it is before any plugin event."""
    try:
        return _digest(file.content_bytes)
    except Exception:
        return None


def keep(
    pages_dir: str,
    context: str,
    file: File,
    markdown: str,
    entry: _Entry,
    search: Any = None,
) -> bool:
    """
    Write the conversion of a page to its file, from the process that converted
    it. Returns whether it is written.
    """
    key = render_cache.conversion_key(context, file, markdown)
    data = encode(key, source_digest(file), entry, search)
    if data is None:
        return False
    try:
        write_file(entry_path(pages_dir, context, file), data)
    except OSError:
        return False
    return True


class _Build:
    """The state of the cache during one build."""

    def __init__(self, root: str) -> None:
        self.root = root
        self.pages = os.path.join(root, "pages")
        # The context of `render_cache` -> the one that holds for other processes.
        self.contexts: dict[str, str | None] = {}
        # Entries read ahead of the conversion: src_uri -> (path, its content).
        self.loaded: dict[str, tuple[str, _Record]] = {}
        self.sources: dict[str, str | None] = {}
        # Whether the `search` plugin will read the HTML of the pages.
        self.search = False
        self.hits = self.misses = 0


class DiskCache:
    """The conversions kept on disk, for the builds of one command."""

    def __init__(self) -> None:
        self.deferred = False
        """Whether to keep new entries in memory until `flush`, as the rebuilds of `mkdocs serve` do."""
        self._queue: dict[str, tuple[str, bytes]] = {}
        self._build: _Build | None = None
        self._building = False
        self._writable = True
        self._prepared: set[str] = set()

    # The build

    def start_build(self, config: MkDocsConfig, pages: int) -> bool:
        """
        Use the cache for a build of this many pages, if it is worth it.

        Returns whether to call `end_build` after the pages are converted: not
        for a build that a plugin runs inside another one.
        """
        if self._building:
            return False
        self._building = True
        path = config.config_file_path
        if pages >= MIN_PAGES and path:
            from mkdocs.structure import prerender

            root = os.path.join(os.path.dirname(os.path.abspath(path)), DIR)
            self._build = _Build(root)
            self._build.search = prerender._wants_search_text(config)
        return True

    def end_build(self) -> None:
        build, self._build = self._build, None
        self._building = False
        if build is None:
            return
        if build.hits or build.misses:
            log.debug(
                f"Reused the conversion of {build.hits} pages from '{build.root}'; "
                f"{build.misses} others changed since."
            )
        if not self.deferred:
            self._prune(build.root)

    def context(self, config: MkDocsConfig, loose: str | None = None) -> str | None:
        """
        What the conversions with this config depend on, to pass to `get` and
        `put`; or None when they can't be kept. `loose` is the context of
        `render_cache` for this config, if known.
        """
        build = self._build
        if build is None:
            return None
        if loose is None:
            loose = render_cache.conversion_context(config)
            if loose is None:
                return None
        try:
            return build.contexts[loose]
        except KeyError:
            context = build.contexts[loose] = persistent_context(config)
            return context

    def _read(self, path: str) -> _Record | None:
        if path in self._queue:
            return decode(self._queue[path][1])
        try:
            with open(path, "rb") as f:
                raw = f.read()
                mtime = os.fstat(f.fileno()).st_mtime
        except OSError:
            return None
        found = decode(raw)
        if found is not None and mtime < time.time() - _DAY and self._writable:
            # Used: keep it for another `MAX_AGE`.
            with contextlib.suppress(OSError):
                os.utime(path)
        return found

    def pending(
        self, config: MkDocsConfig, files: Files, pages: Sequence[File]
    ) -> Sequence[File]:
        """
        The pages that will probably need converting: those whose file or link
        targets changed since their entry was written. Reads the other entries.
        """
        build = self._build
        context = self.context(config)
        if build is None or context is None:
            return pages
        pending = []
        for file in pages:
            path = entry_path(build.pages, context, file)
            found = self._read(path)
            source = build.sources[file.src_uri] = source_digest(file)
            if (
                found is not None
                and source is not None
                and found.source == source
                and found.entry.still_valid(files)
            ):
                build.loaded[file.src_uri] = (path, found)
            else:
                pending.append(file)
        return pending

    def get(self, page: Page, files: Files, context: str) -> _Entry | None:
        """The kept conversion of `page`, if nothing it depends on changed."""
        build = self._build
        if build is None or page.markdown is None:
            return None
        path = entry_path(build.pages, context, page.file)
        loaded = build.loaded.pop(page.file.src_uri, None)
        found = loaded[1] if loaded and loaded[0] == path else self._read(path)
        if (
            found is not None
            and found.key
            == render_cache.conversion_key(context, page.file, page.markdown)
            and found.entry.still_valid(files)
        ):
            build.hits += 1
            entry = found.entry
            if build.search:
                if found.search is None:
                    # Kept by a build without the `search` plugin: add its part.
                    found.search = self._search(entry)
                    self._store(build, path, found)
                else:
                    self._search(entry, found.search)
            return entry
        build.misses += 1
        return None

    @staticmethod
    def _search(entry: _Entry, text: Any = None) -> Any:
        """Give the `search` plugin what it takes from the HTML of a page."""
        from mkdocs.structure import prerender

        if text is None:
            # A worker process of this build may have parsed it.
            text = prerender.search_texts.get(entry.content)
        if text is None:
            try:
                text = prerender._search_text(entry.content)
            except Exception:
                return None
        prerender.search_texts[entry.content] = text
        return text

    def _store(self, build: _Build, path: str, record: _Record) -> None:
        data = encode(record.key, record.source, record.entry, record.search)
        if data is None:
            return
        if self.deferred:
            self._queue[path] = (build.root, data)
        else:
            self._write(build.root, path, data)

    def put(self, page: Page, context: str, entry: _Entry) -> None:
        """Keep the conversion of `page` for later builds."""
        build = self._build
        if build is None or page.markdown is None or not self._writable:
            return
        src_uri = page.file.src_uri
        source = build.sources.pop(src_uri, None) or source_digest(page.file)
        key = render_cache.conversion_key(context, page.file, page.markdown)
        search = self._search(entry) if build.search else None
        path = entry_path(build.pages, context, page.file)
        self._store(build, path, _Record(key, source, entry, search))

    # The directory

    def _prepare(self, root: str) -> None:
        if root in self._prepared:
            return
        os.makedirs(os.path.join(root, "pages"), exist_ok=True)
        # Keep the directory out of Git and of backups, like other tools' caches.
        for name, text in (
            (".gitignore", "# Created by MkDocs.\n*\n"),
            (
                "CACHEDIR.TAG",
                "Signature: 8a477f597d28d172789f06886806bc55\n"
                "# This file is a cache directory tag created by MkDocs.\n"
                "# For information about cache directory tags, see https://bford.info/cachedir/\n",
            ),
        ):
            path = os.path.join(root, name)
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
        self._prepared.add(root)

    def _write(self, root: str, path: str | None, data: bytes = b"") -> bool:
        """Write an entry, or only create the directory for `path=None`."""
        if not self._writable:
            return False
        try:
            self._prepare(root)
            if path is not None:
                write_file(path, data)
        except OSError as e:
            # Such as a read-only directory: build without keeping anything.
            log.debug(f"Not keeping conversions between builds: {e}")
            self._writable = False
        return self._writable

    def for_workers(self, config: MkDocsConfig) -> tuple[str, str] | None:
        """
        The directory and the context for processes that convert pages of this
        build to `keep` their conversions with, if they can be kept.
        """
        build = self._build
        context = self.context(config)
        if build is None or context is None or not self._write(build.root, None):
            return None
        return build.pages, context

    def flush(self) -> None:
        """Write the entries that were kept in memory."""
        queue, self._queue = self._queue, {}
        roots = set()
        for path, (root, data) in queue.items():
            self._write(root, path, data)
            roots.add(root)
        for root in roots:
            self._prune(root)

    def _prune(self, root: str) -> None:
        """Once a day, remove the entries that no build used for `MAX_AGE`."""
        if not self._writable:
            return
        marker = os.path.join(root, "pruned")
        now = time.time()
        try:
            if os.stat(marker).st_mtime > now - _DAY:
                return
        except OSError:
            pass
        try:
            with open(marker, "w", encoding="utf-8"):
                pass
            with os.scandir(os.path.join(root, "pages")) as entries:
                for item in entries:
                    age = MAX_AGE if item.name.endswith(".json.z") else _DAY
                    with contextlib.suppress(OSError):
                        if item.stat().st_mtime < now - age:
                            os.unlink(item.path)
        except OSError:
            pass


@contextlib.contextmanager
def session(enabled: bool) -> Iterator[DiskCache | None]:
    """Use the cache for the builds of a command, unless one is already in use."""
    global active  # noqa: PLW0603
    if not enabled or active is not None:
        yield None
        return
    cache = active = DiskCache()
    try:
        yield cache
    finally:
        active = None
        cache.flush()
