from __future__ import annotations

import functools
import importlib
import importlib.util
import logging
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from typing import Any
from unittest import mock

from mkdocs.commands.build import build
from mkdocs.config import load_config
from mkdocs.exceptions import Abort
from mkdocs.structure import disk_cache, prerender, render_cache
from mkdocs.structure.pages import Page
from mkdocs.tests.base import tempdir

PAGES = 12


def _docs() -> dict[str, str]:
    docs = {
        "index.md": "# Home\n\nSee [the first page](sec/p0.md#part-1).",
        "img.png": "",
    }
    for i in range(PAGES):
        docs[f"sec/p{i}.md"] = (
            f"---\ntitle: Page {i}\n---\n\n# Page {i}\n\n"
            + "\n\n".join(
                f"## Part {j}\n\nText with *emphasis*, `code` and a "
                f"[link](p{(i + 1) % PAGES}.md#part-{j}).\n\n"
                f'<p><img src="../img.png" alt="{j}"></p>'
                for j in range(1, 4)
            )
            + ("\n\n[Broken](missing.md)" if i % 5 == 0 else "")
            + "\n\n!!! note\n    An admonition.\n"
        )
    return docs


CONFIG = """\
site_name: Test
site_url: https://example.com/
markdown_extensions:
  - toc:
      permalink: true
  - admonition
  - attr_list
validation:
  anchors: info
"""


def _site(config: str = CONFIG, docs: dict[str, str] | None = None) -> dict[str, str]:
    docs = _docs() if docs is None else docs
    return {"mkdocs.yml": config, **{f"docs/{k}": v for k, v in docs.items()}}


class _Logs(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        # Tests of the command line leave a filter on this logger that drops
        # a message it has seen before, so its debug messages are no use here.
        if record.name == "mkdocs.commands.build" and record.levelno == logging.DEBUG:
            return
        if any(
            text in message
            for text in (
                "Documentation built in",
                "Converting",
                "to directory:",
                "Reused the conversion",
                "Not keeping",
            )
        ):
            return
        self.lines.append(f"{record.levelname}:{record.name}:{message}")


class DiskCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        for module in (disk_cache, prerender):
            patcher = mock.patch.object(module, "MIN_PAGES", 1)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.converted: list[str] = []
        original = Page._convert

        def convert(page, config, files):
            self.converted.append(page.file.src_uri)
            return original(page, config, files)

        converting = mock.patch.object(Page, "_convert", convert)
        converting.start()
        self.addCleanup(converting.stop)

    def _build(
        self,
        tdir: str,
        *,
        cache: bool = True,
        jobs: int | None = None,
        level: int = logging.INFO,
        **cfg,
    ) -> tuple[dict, list]:
        """Build the site in `tdir`. Returns its files and the log messages."""
        site_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, site_dir)
        config = load_config(os.path.join(tdir, "mkdocs.yml"), site_dir=site_dir, **cfg)
        handler = _Logs()
        logger = logging.getLogger("mkdocs")
        previous_level = logger.level
        logger.addHandler(handler)
        logger.setLevel(level)
        previous_jobs, prerender.jobs = prerender.jobs, jobs
        self.converted.clear()
        try:
            with disk_cache.session(cache):
                build(config)
        finally:
            prerender.jobs = previous_jobs
            logger.removeHandler(handler)
            logger.setLevel(previous_level)
        out = {}
        for root, _, names in os.walk(site_dir):
            for name in names:
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    data = f.read()
                if name.endswith(".html"):
                    data = re.sub(rb"Build Date UTC : .*", b"", data)
                out[os.path.relpath(path, site_dir)] = data
        return out, handler.lines

    def _entries(self, tdir: str) -> list[str]:
        pages = os.path.join(tdir, disk_cache.DIR, "pages")
        if not os.path.isdir(pages):
            return []
        return sorted(os.path.join(pages, name) for name in os.listdir(pages))

    def _record(self, path: str):
        with open(path, "rb") as f:
            return disk_cache.decode(f.read())

    def _assert_same(self, first: tuple[dict, list], second: tuple[dict, list]):
        self.assertEqual(sorted(first[0]), sorted(second[0]))
        for name in first[0]:
            self.assertEqual(first[0][name], second[0][name], name)
        self.assertEqual(first[1], second[1])

    def _write(self, tdir: str, path: str, text: str) -> None:
        with open(os.path.join(tdir, path), "w", encoding="utf-8") as f:
            f.write(text)

    @tempdir(files=_site())
    def test_second_build_converts_nothing_and_is_the_same(self, tdir):
        plain = self._build(tdir, cache=False)
        self.assertEqual(len(self.converted), PAGES + 1)
        self.assertEqual(self._entries(tdir), [])
        # The broken links are warned about.
        self.assertEqual(sum("missing.md" in line for line in plain[1]), 3)

        cold = self._build(tdir)
        self.assertEqual(len(self.converted), PAGES + 1)
        self.assertEqual(len(self._entries(tdir)), PAGES + 1)
        self._assert_same(plain, cold)

        warm = self._build(tdir)
        self.assertEqual(self.converted, [])
        self._assert_same(plain, warm)
        self.assertIn(os.path.join("search", "search_index.json"), warm[0])

    @tempdir(files=_site())
    def test_cache_directory_is_ignored_by_git(self, tdir):
        self._build(tdir)
        root = os.path.join(tdir, disk_cache.DIR)
        with open(os.path.join(root, ".gitignore"), encoding="utf-8") as f:
            self.assertIn("\n*\n", f.read())
        with open(os.path.join(root, "CACHEDIR.TAG"), encoding="utf-8") as f:
            self.assertTrue(
                f.read().startswith("Signature: 8a477f597d28d172789f06886806bc55")
            )

    @tempdir(files=_site())
    def test_only_an_edited_page_is_converted(self, tdir):
        self._build(tdir)
        self._write(
            tdir, "docs/sec/p3.md", "# Page 3\n\nNew text, [home](../index.md)."
        )
        plain = self._build(tdir, cache=False)
        warm = self._build(tdir)
        self.assertEqual(self.converted, ["sec/p3.md"])
        self._assert_same(plain, warm)
        # One file per page: the new conversion replaced the old one.
        self.assertEqual(len(self._entries(tdir)), PAGES + 1)
        self._build(tdir)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_pages_linking_to_a_new_file_are_converted(self, tdir):
        first = self._build(tdir)
        self.assertEqual(sum("missing.md" in line for line in first[1]), 3)
        self._write(tdir, "docs/sec/missing.md", "# No longer missing\n")
        plain = self._build(tdir, cache=False)
        warm = self._build(tdir)
        self.assertEqual(
            sorted(self.converted),
            ["sec/missing.md", "sec/p0.md", "sec/p10.md", "sec/p5.md"],
        )
        self.assertFalse(any("missing.md" in line for line in warm[1]))
        self._assert_same(plain, warm)

    @tempdir(files=_site())
    def test_warnings_of_reused_pages_fail_a_strict_build(self, tdir):
        self._build(tdir)
        with self.assertRaises(Abort):
            self._build(tdir, strict=True)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_extension_config_change_converts_everything(self, tdir):
        self._build(tdir)
        config = CONFIG.replace("permalink: true", "permalink: '#'")
        self._write(tdir, "mkdocs.yml", config)
        plain = self._build(tdir, cache=False)
        warm = self._build(tdir)
        self.assertEqual(len(self.converted), PAGES + 1)
        self._assert_same(plain, warm)
        self._build(tdir)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_other_logging_level_doesnt_reuse(self, tdir):
        # A page converted without its debug messages can't log them later.
        self._build(tdir, level=logging.INFO)
        plain = self._build(tdir, cache=False, level=logging.DEBUG)
        verbose = self._build(tdir, level=logging.DEBUG)
        self.assertEqual(len(self.converted), PAGES + 1)
        self._assert_same(plain, verbose)
        self._build(tdir, level=logging.DEBUG)
        self.assertEqual(self.converted, [])

    @tempdir(
        files=_site(CONFIG.replace("  - admonition\n", "  - admonition\n  - meta\n"))
    )
    def test_use_directory_urls_change_converts_everything(self, tdir):
        self._build(tdir)
        plain = self._build(tdir, cache=False, use_directory_urls=False)
        warm = self._build(tdir, use_directory_urls=False)
        self.assertEqual(len(self.converted), PAGES + 1)
        self._assert_same(plain, warm)

    @tempdir(
        files=_site(
            CONFIG.replace(
                "  - admonition\n", "  - admonition\n  - pymdownx.snippets\n"
            )
        )
    )
    def test_not_used_with_an_extension_that_reads_files(self, tdir):
        if importlib.util.find_spec("pymdownx") is None:
            self.skipTest("pymdownx is not installed")
        self._build(tdir)
        self._build(tdir)
        self.assertEqual(len(self.converted), PAGES + 1)
        self.assertFalse(os.path.exists(os.path.join(tdir, ".cache")))

    @tempdir(files=_site())
    def test_not_used_for_a_small_site(self, tdir):
        with mock.patch.object(disk_cache, "MIN_PAGES", PAGES + 2):
            self._build(tdir)
            self._build(tdir)
        self.assertEqual(len(self.converted), PAGES + 1)
        self.assertFalse(os.path.exists(os.path.join(tdir, ".cache")))

    @tempdir(files=_site())
    def test_files_that_are_not_entries_are_ignored(self, tdir):
        plain = self._build(tdir, cache=False)
        self._build(tdir)
        entries = self._entries(tdir)
        with open(entries[0], "wb") as f:
            f.write(b"not an entry")
        with open(entries[1], "rb") as f:
            data = f.read()
        with open(entries[1], "wb") as f:
            f.write(data[: len(data) // 2])
        with open(entries[2], "wb") as f:
            f.write(disk_cache.zlib.compress(b'{"format": %d}' % disk_cache.FORMAT))
        warm = self._build(tdir)
        self.assertEqual(len(self.converted), 3)
        self._assert_same(plain, warm)
        self._build(tdir)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_entry_of_another_format_is_ignored(self, tdir):
        self._build(tdir)
        with mock.patch.object(disk_cache, "FORMAT", disk_cache.FORMAT + 1):
            self._build(tdir)
            self.assertEqual(len(self.converted), PAGES + 1)
            self._build(tdir)
            self.assertEqual(self.converted, [])

    @tempdir(files={**_site(), ".cache": "a file, not a directory"})
    def test_build_works_when_the_directory_cant_be_written(self, tdir):
        plain = self._build(tdir, cache=False)
        first = self._build(tdir)
        self._assert_same(plain, first)
        second = self._build(tdir, jobs=2)
        self._assert_same(plain, second)
        self.assertTrue(os.path.isfile(os.path.join(tdir, ".cache")))

    @tempdir(files=_site())
    def test_processes_keep_their_conversions(self, tdir):
        plain = self._build(tdir, cache=False)
        puts: list[str] = []
        original = disk_cache.DiskCache.put

        def put(cache, page, context, entry):
            puts.append(page.file.src_uri)
            return original(cache, page, context, entry)

        with mock.patch.object(disk_cache.DiskCache, "put", put):
            cold = self._build(tdir, jobs=2)
        # Converted and written by the other processes, not by this one.
        self.assertEqual(self.converted, [])
        self.assertEqual(puts, [])
        self.assertEqual(len(self._entries(tdir)), PAGES + 1)
        self._assert_same(plain, cold)

        with mock.patch.object(prerender, "Prerender") as started:
            warm = self._build(tdir, jobs=2)
        started.assert_not_called()
        self.assertEqual(self.converted, [])
        self._assert_same(plain, warm)

    @tempdir(files=_site())
    def test_processes_only_convert_changed_pages(self, tdir):
        self._build(tdir, jobs=2)
        for i in (2, 4, 6):
            self._write(tdir, f"docs/sec/p{i}.md", f"# Page {i}\n\nChanged.")
        plain = self._build(tdir, cache=False)
        given: list[list[str]] = []
        original = prerender.Prerender.__init__

        def init(self, config, files, pages, workers, keep=None):
            given.append([f.src_uri for f in pages])
            original(self, config, files, pages, workers, keep)

        with (
            mock.patch.object(prerender.Prerender, "__init__", init),
            mock.patch.object(prerender, "_CHUNK", 1),
        ):
            warm = self._build(tdir, jobs=2)
        self.assertEqual(given, [["sec/p2.md", "sec/p4.md", "sec/p6.md"]])
        self.assertEqual(self.converted, [])
        self._assert_same(plain, warm)
        self._build(tdir, jobs=2)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_markdown_changed_by_a_plugin(self, tdir):
        hook = os.path.join(tdir, "hook.py")
        self._write(
            tdir,
            "hook.py",
            "import os\n"
            "def on_page_markdown(markdown, page, **kwargs):\n"
            "    if page.file.src_uri.endswith('1.md'):\n"
            "        return markdown + '\\n\\n' + os.environ['MKDOCS_TEST_TEXT']\n"
            "    return markdown\n",
        )
        with mock.patch.dict(os.environ, {"MKDOCS_TEST_TEXT": "One."}):
            self._build(tdir, hooks=[hook])
            self._build(tdir, hooks=[hook])
            self.assertEqual(self.converted, [])
        # The source files are the same, but not what the plugin makes of two.
        with mock.patch.dict(os.environ, {"MKDOCS_TEST_TEXT": "Two."}):
            plain = self._build(tdir, cache=False, hooks=[hook])
            warm = self._build(tdir, hooks=[hook], jobs=2)
            self.assertEqual(sorted(self.converted), ["sec/p1.md", "sec/p11.md"])
            self._assert_same(plain, warm)
            self.assertIn(b"Two.", warm[0][os.path.join("sec", "p1", "index.html")])

    @tempdir(
        files=_site(
            "site_name: Test\nsite_url: https://example.com/\n"
            "languages:\n  en: English\n  zh: 简体中文\n",
            {
                **_docs(),
                **{
                    f"sec/p{i}.zh.md": f"# 第 {i} 页\n\n[下一页](p{i + 1}.md)"
                    for i in range(5)
                },
            },
        )
    )
    def test_multi_language(self, tdir):
        plain = self._build(tdir, cache=False)
        cold = self._build(tdir)
        self._assert_same(plain, cold)
        warm = self._build(tdir)
        self.assertEqual(self.converted, [])
        self._assert_same(plain, warm)

    @tempdir(files=_site())
    def test_serve_starts_from_the_kept_conversions(self, tdir):
        plain = self._build(tdir, cache=False)
        self._build(tdir)
        cache = render_cache.RenderCache()
        with mock.patch.object(render_cache, "active", cache):
            cache.start_build()
            first = self._build(tdir)
            self.assertEqual(self.converted, [])
            self.assertFalse(cache.is_empty())
        self._assert_same(plain, first)

    @tempdir(files=_site())
    def test_rebuilds_of_serve_write_when_it_stops(self, tdir):
        memory = render_cache.RenderCache()
        site_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, site_dir)

        def rebuild():
            memory.start_build()
            self.converted.clear()
            with self.assertLogs("mkdocs"):
                build(load_config(os.path.join(tdir, "mkdocs.yml"), site_dir=site_dir))

        with mock.patch.object(render_cache, "active", memory):
            with disk_cache.session(True) as disk:
                assert disk is not None
                rebuild()
                self.assertEqual(len(self.converted), PAGES + 1)
                disk.deferred = True
                before = {p: os.stat(p).st_mtime_ns for p in self._entries(tdir)}
                self.assertEqual(len(before), PAGES + 1)
                self._write(tdir, "docs/sec/p3.md", "# Page 3\n\nEdited.")
                rebuild()
                self.assertEqual(self.converted, ["sec/p3.md"])
                rebuild()
                self.assertEqual(self.converted, [])
                # Nothing is written while serving.
                after = {p: os.stat(p).st_mtime_ns for p in self._entries(tdir)}
                self.assertEqual(after, before)
            after = {p: os.stat(p).st_mtime_ns for p in self._entries(tdir)}
            self.assertEqual(len(after), PAGES + 1)
            self.assertEqual(sum(after[p] != before[p] for p in before), 1)
        self._build(tdir)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_unused_entries_are_removed_after_a_month(self, tdir):
        self._build(tdir)
        entries = self._entries(tdir)
        os.unlink(os.path.join(tdir, "docs", "sec", "p3.md"))
        marker = os.path.join(tdir, disk_cache.DIR, "pruned")
        self.assertTrue(os.path.exists(marker))

        def age(path: str, days: float) -> None:
            then = time.time() - days * 24 * 3600
            os.utime(path, (then, then))

        for path in entries:
            age(path, 40)
        # Not looked at again within a day.
        self._build(tdir)
        self.assertEqual(len(self._entries(tdir)), PAGES + 1)
        for path in entries:
            age(path, 40)
        age(marker, 2)
        self._build(tdir)
        # The pages that link to the removed one were converted again; the
        # others were used, so they stay. Only the removed page's entry goes.
        self.assertEqual(len(self._entries(tdir)), PAGES)
        self._build(tdir)
        self.assertEqual(self.converted, [])

    @tempdir(files=_site())
    def test_search_text_is_added_to_entries_without_it(self, tdir):
        self._build(tdir, plugins=[])
        record = self._record(self._entries(tdir)[0])
        assert record is not None
        self.assertIsNone(record.search)
        plain = self._build(tdir, cache=False)
        warm = self._build(tdir)
        self.assertEqual(self.converted, [])
        self._assert_same(plain, warm)
        record = self._record(self._entries(tdir)[0])
        assert record is not None
        self.assertIsNotNone(record.search)

    def test_no_cache_without_a_config_file(self):
        from mkdocs.tests.base import load_config as load_dict_config

        docs_dir = tempfile.mkdtemp()
        site_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, docs_dir)
        self.addCleanup(shutil.rmtree, site_dir)
        for name, text in _docs().items():
            path = os.path.join(docs_dir, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        config = load_dict_config(docs_dir=docs_dir, site_dir=site_dir)
        config.config_file_path = None  # type: ignore[assignment]
        with disk_cache.session(True), self.assertLogs("mkdocs"):
            build(config)
        self.assertEqual(len(self.converted), PAGES + 1)


class _Color:
    pass


def _slug(value, separator, *, case="lower"):
    return value


class PersistentContextTests(unittest.TestCase):
    def _context(self, tdir: str, config: str) -> str | None:
        path = os.path.join(tdir, "mkdocs.yml")
        with open(path, "w", encoding="utf-8") as f:
            f.write("site_name: Test\n" + config)
        os.makedirs(os.path.join(tdir, "docs"), exist_ok=True)
        return disk_cache.persistent_context(load_config(path))

    @tempdir()
    def test_same_config_same_context(self, tdir):
        config = "markdown_extensions:\n  - toc:\n      permalink: true\n"
        first = self._context(tdir, config)
        self.assertIsNotNone(first)
        self.assertEqual(first, self._context(tdir, config))
        self.assertNotEqual(first, self._context(tdir, config.replace("true", "false")))
        self.assertNotEqual(first, self._context(tdir, config + "  - admonition\n"))
        self.assertNotEqual(
            first, self._context(tdir, config + "validation:\n  anchors: warn\n")
        )

    @tempdir()
    def test_function_in_config(self, tdir):
        name = f"{__name__}._slug"
        partial = (
            "markdown_extensions:\n  - toc:\n      slugify: "
            "!!python/object/apply:functools.partial\n"
            f"        args:\n          - !!python/name:{name}\n"
            "        kwds:\n          case: CASE\n"
        )
        lower = self._context(tdir, partial.replace("CASE", "lower"))
        self.assertIsNotNone(lower)
        # Not by the address of the function, which another process doesn't share.
        self.assertEqual(lower, self._context(tdir, partial.replace("CASE", "lower")))
        self.assertNotEqual(
            lower, self._context(tdir, partial.replace("CASE", "upper"))
        )

    def test_values_without_a_lasting_description(self):
        modules: set[str] = set()
        for value in (lambda x: x, _Color(), _Color().__init__, object()):
            with self.assertRaises(render_cache._Unstable):
                disk_cache._persistent(value, modules)

        def local():
            pass

        with self.assertRaises(render_cache._Unstable):
            disk_cache._persistent(local, modules)
        self.assertEqual(
            disk_cache._persistent(functools.partial(_slug, case="x"), modules),
            ("partial", ("named", __name__, "_slug"), [], ("dict", [("'case'", "x")])),
        )
        self.assertIn(__name__, modules)

    @tempdir()
    def test_extension_instance_is_not_kept(self, tdir):
        from markdown.extensions.tables import TableExtension

        path = os.path.join(tdir, "mkdocs.yml")
        with open(path, "w", encoding="utf-8") as f:
            f.write("site_name: Test\n")
        os.makedirs(os.path.join(tdir, "docs"))
        config = load_config(path)
        self.assertIsNotNone(disk_cache.persistent_context(config))
        extension = TableExtension()
        with mock.patch.object(TableExtension, "mkdocs_cacheable", True, create=True):
            config.markdown_extensions.append(extension)
            # `mkdocs serve` reuses its conversions, but not another process.
            self.assertIsNotNone(render_cache.conversion_context(config))
            self.assertIsNone(disk_cache.persistent_context(config))

    @tempdir()
    def test_source_of_a_local_extension(self, tdir):
        package = os.path.join(tdir, "lib", "local_ext_for_test")
        os.makedirs(package)

        def write(name: str, text: str) -> None:
            with open(os.path.join(package, name), "w", encoding="utf-8") as f:
                f.write(text)

        write(
            "__init__.py",
            "from markdown.extensions import Extension\n"
            "mkdocs_cacheable = True\n"
            "class Ext(Extension):\n    def extendMarkdown(self, md):\n        pass\n"
            "def makeExtension(**kwargs):\n    return Ext(**kwargs)\n",
        )
        write("helper.py", "VALUE = 1\n")
        config = "markdown_extensions:\n  - local_ext_for_test\n"
        sys.path.insert(0, os.path.dirname(package))
        importlib.invalidate_caches()
        try:
            first = self._context(tdir, config)
            self.assertIsNotNone(first)
            self.assertEqual(first, self._context(tdir, config))
            write("helper.py", "VALUE = 2\n")
            self.assertNotEqual(first, self._context(tdir, config))
        finally:
            sys.path.remove(os.path.dirname(package))
            sys.modules.pop("local_ext_for_test", None)

    @tempdir()
    def test_icons_that_the_emoji_extension_reads(self, tdir):
        icons = os.path.join(tdir, "icons", "brand")
        os.makedirs(icons)

        def write(text: str) -> None:
            with open(os.path.join(icons, "logo.svg"), "w", encoding="utf-8") as f:
                f.write(text)

        write("<svg>1</svg>")
        config = mock.Mock(
            markdown_extensions=["toc"],
            mdx_configs={
                "pymdownx.emoji": {
                    "options": {"custom_icons": [os.path.join(tdir, "icons")]}
                }
            },
            use_directory_urls=True,
            validation={},
        )
        first = disk_cache.persistent_context(config)
        self.assertIsNotNone(first)
        self.assertEqual(first, disk_cache.persistent_context(config))
        write("<svg>2</svg>")
        self.assertNotEqual(first, disk_cache.persistent_context(config))

    def test_installed_packages_are_part_of_the_context(self):
        config = mock.Mock(
            markdown_extensions=["toc"],
            mdx_configs={},
            use_directory_urls=True,
            validation={},
        )
        first = disk_cache.persistent_context(config)
        self.assertIsNotNone(first)
        with mock.patch.object(
            disk_cache, "_installed", return_value=["markdown-99.0.dist-info"]
        ):
            self.assertNotEqual(first, disk_cache.persistent_context(config))


class EncodeTests(unittest.TestCase):
    def _entry(self, **changes) -> render_cache._Entry:
        values: dict[str, Any] = dict(
            content="<h1 id='a'>A \ud83d\ude00 \u4e2d</h1>",
            toc_tokens=[{"level": 1, "id": "a", "name": "A", "children": []}],
            title="A",
            present_anchor_ids={"a", "b"},
            links_to_anchors={"x.md": {"part": "x.md#part"}},
            logs=[
                logging.LogRecord(
                    "mkdocs.structure.pages",
                    logging.WARNING,
                    "p.py",
                    3,
                    "A %s",
                    ("b",),
                    None,
                )
            ],
            lookups={"x.md": ("x/", "INCLUDED"), "y.md": None},
        )
        values.update(changes)
        return render_cache._Entry(**values)

    def test_round_trip(self):
        entry = self._entry()
        data = disk_cache.encode("key", "source", entry)
        assert data is not None
        record = disk_cache.decode(data)
        assert record is not None
        self.assertEqual((record.key, record.source), ("key", "source"))
        got = record.entry
        self.assertEqual(got.content, entry.content)
        self.assertEqual(got.toc_tokens, entry.toc_tokens)
        self.assertEqual(got.title, entry.title)
        self.assertEqual(got.present_anchor_ids, entry.present_anchor_ids)
        self.assertEqual(got.links_to_anchors, entry.links_to_anchors)
        self.assertEqual(got.lookups, entry.lookups)
        (log,) = got.logs
        self.assertEqual(
            (log.name, log.levelno, log.getMessage(), log.lineno),
            ("mkdocs.structure.pages", logging.WARNING, "A b", 3),
        )

    def test_values_that_json_would_change_are_not_kept(self):
        class Safe(str):
            pass

        self.assertIsNone(
            disk_cache.encode("k", None, self._entry(content=Safe("<p>x</p>")))
        )
        self.assertIsNone(disk_cache.encode("k", None, self._entry(title=Safe("x"))))
        tokens = [{"level": 1, "id": "a", "name": Safe("A"), "children": []}]
        self.assertIsNone(disk_cache.encode("k", None, self._entry(toc_tokens=tokens)))
        tokens = [{"level": 1, "id": "a", "name": "A", "children": ()}]
        self.assertIsNone(disk_cache.encode("k", None, self._entry(toc_tokens=tokens)))

    def test_decode_rejects_other_shapes(self):
        import json
        import zlib

        good = disk_cache.encode("key", "source", self._entry())
        assert good is not None
        data = json.loads(zlib.decompress(good))
        self.assertIsNotNone(disk_cache.decode(good))
        for change in (
            {"content": 5},
            {"key": None},
            {"toc": {"a": 1}},
            {"anchors": [1]},
            {"links": [["x.md", {"a": 1}]]},
            {"lookups": [["x.md", ["only-one"]]]},
            {"logs": [["name", "WARNING", "p.py", 3, "msg", None, None]]},
            {"search": ["text", [[1, "t"]]]},
            {"format": disk_cache.FORMAT + 1},
        ):
            raw = zlib.compress(json.dumps({**data, **change}).encode())
            self.assertIsNone(disk_cache.decode(raw), change)
        self.assertIsNone(disk_cache.decode(b""))
        self.assertIsNone(disk_cache.decode(zlib.compress(b"[]")))
        self.assertIsNone(disk_cache.decode(good + b"more"))
        with mock.patch.object(disk_cache, "_MAX_ENTRY", 10):
            self.assertIsNone(disk_cache.decode(good))


if __name__ == "__main__":
    unittest.main()
