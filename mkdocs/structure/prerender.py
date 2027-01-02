"""
Convert pages from Markdown to HTML in other processes during `mkdocs build`.

Converting Markdown takes most of the time of a build, one page after the
other. When every Markdown extension of the site is known to depend only on the
Markdown and its config (the same rule as the cache of `mkdocs serve`, see
`render_cache`), worker processes convert the pages ahead of the build, each
from the Markdown in its file.

The build itself doesn't change: plugin events run in the same order, in this
process. When a page's Markdown after the `on_page_markdown` events is the one
a worker converted, and its links still point to the same files, the page takes
the worker's result, and the worker's log messages are logged as if the page had
been converted here. Otherwise the page is converted here, as before. The built
site is the same either way.

Only `mkdocs build` and the first build of `mkdocs serve` on the command line
use workers, as starting a process may import the `__main__` module again,
which a script that calls `mkdocs.build()` may not expect. In `mkdocs serve`,
the pages converted by workers also fill the cache of the rebuilds.
"""

from __future__ import annotations

import functools
import logging
import os
import pickle
import types
from typing import TYPE_CHECKING, Any, cast

from mkdocs.structure import render_cache

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from mkdocs.config.defaults import MkDocsConfig
    from mkdocs.structure.files import File, Files
    from mkdocs.structure.pages import Page

log = logging.getLogger(__name__)

jobs: int | None = None
"""
How many processes may convert pages: `None` for none (the default), `0` for
one per CPU. Set by `mkdocs build` and `mkdocs serve` on the command line.
"""

MIN_PAGES = 64
"""Below this many pages, starting the processes costs more than it saves."""

MAX_AUTO_JOBS = 8
"""With one process per CPU, at most this many: more mostly use more memory."""

_CHUNK = 8
# After this many pages that couldn't use a worker's result and none that could,
# something changes the Markdown of every page: stop converting ahead.
_GIVE_UP_AFTER = 8

active: Prerender | None = None
"""The conversions of the build in progress, if any."""

search_texts: dict[str, Any] = {}
"""
The text that the `search` plugin finds in the HTML of pages, by HTML, parsed
by the workers along with the conversion. Emptied at the end of the build.
"""


def _cpu_count() -> int:
    count = getattr(os, "process_cpu_count", None)
    if count is not None:
        return count() or 1
    try:
        return len(os.sched_getaffinity(0))  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def worker_count(pages: int) -> int:
    """The number of processes to start for this many pages, or 0 for none."""
    if jobs is None or jobs == 1 or pages < MIN_PAGES:
        return 0
    n = jobs if jobs > 0 else min(_cpu_count(), MAX_AUTO_JOBS)
    n = min(n, (pages + _CHUNK - 1) // _CHUNK)
    return n if n > 1 else 0


def _namespace(value: Any) -> Any:
    """A plain copy of a config section, which `pickle` can take."""
    if isinstance(value, dict) or hasattr(value, "items"):
        return types.SimpleNamespace(
            **{str(k): _namespace(v) for k, v in value.items()}
        )
    return value


class _ConvertConfig:
    """What `Page._convert` reads of the config: all that workers get."""

    def __init__(self, config: MkDocsConfig) -> None:
        self.markdown_extensions = list(config.markdown_extensions)
        self.mdx_configs = dict(config.mdx_configs or {})
        self.validation = _namespace(config.validation)
        self.use_directory_urls = config.use_directory_urls

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)


_FILE_SKIP = frozenset(["page"])


def _copy_file(file: File) -> File:
    """A copy of a file without its page, for a worker to resolve links with."""
    from mkdocs.structure.files import File

    copy = File.__new__(File)
    state = {k: v for k, v in vars(file).items() if k not in _FILE_SKIP}
    copy.__dict__.update(state)
    # Computed on first use, and plugins may have changed them: keep the values.
    copy.url = file.url
    copy.dest_uri = file.dest_uri
    copy.abs_src_path = file.abs_src_path
    return copy


def _logger_levels() -> dict[str, int]:
    levels = {"": logging.getLogger().level}
    for name, logger in logging.Logger.manager.loggerDict.items():
        if isinstance(logger, logging.Logger) and logger.level != logging.NOTSET:
            levels[name] = logger.level
    return levels


# The state of a worker process.
_worker: dict[str, Any] = {}


def _init_worker(payload: bytes, levels: dict[str, int]) -> None:
    from mkdocs.structure.files import Files

    # Log messages are sent back to the build, not printed here: a forked
    # process starts with the handlers of the build.
    loggers = [logging.getLogger()] + [
        logger
        for logger in logging.Logger.manager.loggerDict.values()
        if isinstance(logger, logging.Logger)
    ]
    for logger in loggers:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
    for name, level in levels.items():
        logging.getLogger(name or None).setLevel(level)
    logging.lastResort = None  # type: ignore[assignment]

    context, config, files, parse_search, keep = pickle.loads(payload)
    _worker.update(
        context=context,
        config=config,
        files=Files(files),
        parse_search=parse_search,
        keep=keep,
    )


def _sanitize(record: logging.LogRecord) -> logging.LogRecord:
    # The arguments may not survive `pickle`: send the message itself.
    record.msg = record.getMessage()
    record.args = None
    if record.exc_info:
        if not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        record.exc_info = None
    return record


def _search_text(content: str) -> Any:
    from mkdocs.contrib.search import search_index

    return search_index._page_texts(content)


# The page, its key, its conversion, its text for the search index, and whether
# the conversion is kept on disk for later builds.
_Result = tuple[str, "str | None", "render_cache._Entry | None", Any, bool]


def _convert_chunk(src_uris: Sequence[str]) -> list[_Result]:
    from mkdocs.structure.pages import Page
    from mkdocs.utils import meta

    context: str = _worker["context"]
    config: _ConvertConfig = _worker["config"]
    files: Files = _worker["files"]
    keep: tuple[str, str] | None = _worker["keep"]
    results: list[_Result] = []
    for src_uri in src_uris:
        file = files.get_file_from_path(src_uri)
        try:
            assert file is not None
            markdown, _ = meta.get_data(file.content_string)
            page = Page.__new__(Page)
            page.file = file
            page.markdown = markdown
            # `Page._convert` only reads what `_ConvertConfig` holds.
            convert = functools.partial(page._convert, cast("MkDocsConfig", config))
            entry = render_cache.record_conversion(page, files, convert)
        except Exception:
            # Converted in the build instead, which reports the error.
            results.append((src_uri, None, None, None, False))
            continue
        entry.logs = [_sanitize(r) for r in entry.logs]
        text = None
        if _worker["parse_search"]:
            try:
                text = _search_text(entry.content)
            except Exception:
                pass
        kept = False
        if keep is not None:
            # Writing it here leaves the build's own process free.
            from mkdocs.structure import disk_cache

            try:
                kept = disk_cache.keep(*keep, file, markdown, entry, text)
            except Exception:
                pass
        key = render_cache.conversion_key(context, file, markdown)
        results.append((src_uri, key, entry, text, kept))
    return results


def _wants_search_text(config: MkDocsConfig) -> bool:
    from mkdocs.contrib.search import SearchPlugin

    return any(
        isinstance(plugin, SearchPlugin) and plugin.config.indexing != "titles"
        for plugin in config.plugins.values()
    )


class Prerender:
    """Pages being converted by worker processes, ahead of the build."""

    def __init__(
        self,
        config: MkDocsConfig,
        files: Files,
        pages: Sequence[File],
        workers: int,
        keep: tuple[str, str] | None = None,
    ) -> None:
        """
        `keep` is what `disk_cache.DiskCache.for_workers` gave, for the workers
        to keep their conversions for later builds.
        """
        from concurrent.futures import ProcessPoolExecutor

        self.context = render_cache.conversion_context(config)
        self._keep = keep
        self._kept: set[str] = set()
        self._results: dict[
            str, tuple[str | None, render_cache._Entry | None, Any, bool]
        ] = {}
        self._pending: set[str] = set()
        self._iter: Iterator[list] | None = None
        self._executor: ProcessPoolExecutor | None = None
        self.hits = self.misses = 0
        if self.context is None:
            return
        try:
            payload = pickle.dumps(
                (
                    self.context,
                    _ConvertConfig(config),
                    [_copy_file(f) for f in files],
                    _wants_search_text(config),
                    keep,
                ),
                protocol=pickle.HIGHEST_PROTOCOL,
            )
        except Exception as e:
            log.debug(f"Converting pages one by one: the config can't be sent: {e!r}")
            self.context = None
            return
        src_uris = [f.src_uri for f in pages]
        chunks = [src_uris[i : i + _CHUNK] for i in range(0, len(src_uris), _CHUNK)]
        try:
            self._executor = ProcessPoolExecutor(
                max_workers=workers,
                initializer=_init_worker,
                initargs=(payload, _logger_levels()),
            )
            self._iter = self._executor.map(_convert_chunk, chunks)
        except Exception as e:
            log.debug(f"Converting pages one by one: {e!r}")
            self.close()
            return
        self._pending = set(src_uris)
        log.debug(f"Converting {len(src_uris)} pages in {workers} processes.")

    def _result(
        self, src_uri: str
    ) -> tuple[str | None, render_cache._Entry | None, Any, bool] | None:
        if src_uri not in self._pending:
            return None
        self._pending.discard(src_uri)
        while src_uri not in self._results:
            if self._iter is None:
                return None
            try:
                chunk = next(self._iter)
            except Exception as e:  # Such as a worker that died.
                log.debug(f"Converting the other pages one by one: {e!r}")
                self.close()
                return None
            for uri, key, entry, text, kept in chunk:
                self._results[uri] = (key, entry, text, kept)
        return self._results.pop(src_uri)

    def kept(self, page: Page, context: str) -> bool:
        """Whether the worker that converted `page` kept its entry with this context."""
        return (
            self._keep is not None
            and self._keep[1] == context
            and page.file.src_uri in self._kept
        )

    def render(self, page: Page, config: MkDocsConfig, files: Files) -> bool:
        """Give `page` the result of its conversion by a worker, if it can use it."""
        entry = self.entry(page, config, files)
        if entry is None:
            return False
        render_cache.apply_entry(page, entry, files)
        return True

    def entry(
        self, page: Page, config: MkDocsConfig, files: Files
    ) -> render_cache._Entry | None:
        """The result of converting `page` in a worker, if the page can use it."""
        if self.context is None or page.markdown is None:
            return None
        result = self._result(page.file.src_uri)
        if result is None:
            return None
        key, entry, text, kept = result
        # Plugins may change the config during the build, as well as the page.
        if (
            key is None
            or entry is None
            or render_cache.conversion_context(config) != self.context
            or key
            != render_cache.conversion_key(self.context, page.file, page.markdown)
            or not entry.still_valid(files)
        ):
            self.misses += 1
            if self.misses >= _GIVE_UP_AFTER and not self.hits:
                log.debug(
                    "Converting the other pages one by one: their Markdown changed."
                )
                self.close()
            return None
        self.hits += 1
        if text is not None:
            search_texts[entry.content] = text
        if kept:
            self._kept.add(page.file.src_uri)
        return entry

    def close(self) -> None:
        self.context = None
        self._iter = None
        self._pending.clear()
        self._results.clear()
        self._kept.clear()
        if self._executor is not None:
            executor, self._executor = self._executor, None
            executor.shutdown(wait=True, cancel_futures=True)
