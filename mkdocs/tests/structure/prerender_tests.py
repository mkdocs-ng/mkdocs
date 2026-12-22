from __future__ import annotations

import logging
import os
import re
import tempfile
import unittest
from unittest import mock

from mkdocs.commands.build import build
from mkdocs.structure import prerender
from mkdocs.tests.base import load_config, tempdir

PAGES = 24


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


class _Logs(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if any(
            text in message
            for text in ("Documentation built in", "Converting", "to directory:")
        ):
            return
        self.lines.append(f"{record.levelname}:{record.name}:{message}")


class PrerenderTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(prerender, "MIN_PAGES", 1)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _build(self, docs_dir: str, jobs: int | None, **cfg) -> tuple[dict, list]:
        site_dir = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(site_dir))
        if "config_file" in cfg:
            from mkdocs.config import load_config as load_config_file

            config = load_config_file(cfg["config_file"], site_dir=site_dir)
        else:
            config = load_config(docs_dir=docs_dir, site_dir=site_dir, **cfg)
        handler = _Logs()
        logger = logging.getLogger("mkdocs")
        level = logger.level
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        previous, prerender.jobs = prerender.jobs, jobs
        try:
            build(config)
        finally:
            prerender.jobs = previous
            logger.removeHandler(handler)
            logger.setLevel(level)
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

    def _assert_same(self, docs_dir: str, **cfg) -> list[bool]:
        """Build the site with and without workers, and return which pages used them."""
        plain, plain_logs = self._build(docs_dir, None, **cfg)
        used: list[bool] = []
        original = prerender.Prerender.render

        def render(self, page, config, files):
            result = original(self, page, config, files)
            used.append(result)
            return result

        with mock.patch.object(prerender.Prerender, "render", render):
            parallel, parallel_logs = self._build(docs_dir, 2, **cfg)
        self.assertEqual(sorted(parallel), sorted(plain))
        for name in plain:
            self.assertEqual(parallel[name], plain[name], name)
        self.assertEqual(parallel_logs, plain_logs)
        return used

    @tempdir(files=_docs())
    def test_same_site_and_logs(self, docs_dir):
        used = self._assert_same(
            docs_dir,
            markdown_extensions=["toc", "admonition", "attr_list"],
            validation={"anchors": "info"},
        )
        self.assertEqual(used, [True] * (PAGES + 1))

    @tempdir(files=_docs())
    def test_first_serve_build_fills_the_cache(self, docs_dir):
        from mkdocs.structure import render_cache

        cfg = {"markdown_extensions": ["toc", "admonition", "attr_list"]}
        plain, plain_logs = self._build(docs_dir, None, **cfg)
        cache = render_cache.RenderCache()
        used: list[bool] = []
        original = prerender.Prerender.entry

        def entry(self, page, config, files):
            result = original(self, page, config, files)
            used.append(result is not None)
            return result

        with (
            mock.patch.object(render_cache, "active", cache),
            mock.patch.object(prerender.Prerender, "entry", entry),
        ):
            cache.start_build()
            first, first_logs = self._build(docs_dir, 2, **cfg)
            self.assertEqual(used, [True] * (PAGES + 1))
            self.assertFalse(cache.is_empty())
            # A rebuild takes every page from the cache, without workers.
            used.clear()
            cache.start_build()
            second, _ = self._build(docs_dir, 2, **cfg)
            self.assertEqual(used, [])
        self.assertEqual(first, plain)
        self.assertEqual(second, plain)
        self.assertEqual(first_logs, plain_logs)

    @tempdir(files=_docs())
    def test_same_site_readthedocs_no_directory_urls(self, docs_dir):
        self._assert_same(
            docs_dir,
            theme={"name": "readthedocs"},
            use_directory_urls=False,
            markdown_extensions=["toc", "admonition"],
        )

    @tempdir(
        files={
            "mkdocs.yml": "site_name: Test\nsite_url: https://example.com/\n"
            "languages:\n  en: English\n  zh: 简体中文\n",
            **{f"docs/{k}": v for k, v in _docs().items()},
            **{
                f"docs/sec/p{i}.zh.md": f"# 第 {i} 页\n\n[下一页](p{i + 1}.md)"
                for i in range(10)
            },
        }
    )
    def test_same_site_multi_language(self, tdir):
        used = self._assert_same(tdir, config_file=os.path.join(tdir, "mkdocs.yml"))
        # Both languages, translated pages included.
        self.assertEqual(used, [True] * 2 * (PAGES + 1))

    @tempdir(files=_docs())
    def test_markdown_changed_by_plugin(self, docs_dir):
        hooks_dir = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(hooks_dir))
        hook = os.path.join(hooks_dir, "hook.py")
        with open(hook, "w", encoding="utf-8") as f:
            f.write(
                "def on_page_markdown(markdown, page, **kwargs):\n"
                "    if page.file.src_uri.endswith('1.md'):\n"
                "        return markdown + '\\n\\nAdded [here](nowhere.md).'\n"
                "    return markdown\n"
            )
        used = self._assert_same(docs_dir, markdown_extensions=["toc"], hooks=[hook])
        changed = sum(1 for i in range(PAGES) if str(i).endswith("1"))
        self.assertEqual(used.count(False), changed)
        self.assertEqual(used.count(True), PAGES + 1 - changed)

    @tempdir(files=_docs())
    def test_gives_up_when_every_page_changes(self, docs_dir):
        hooks_dir = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(hooks_dir))
        hook = os.path.join(hooks_dir, "hook.py")
        with open(hook, "w", encoding="utf-8") as f:
            f.write(
                "def on_page_markdown(markdown, **kwargs):\n"
                "    return markdown + '\\n\\nChanged.'\n"
            )
        closed: list[bool] = []
        original = prerender.Prerender.close

        def close(self):
            closed.append(self._executor is not None)
            original(self)

        with mock.patch.object(prerender.Prerender, "close", close):
            used = self._assert_same(docs_dir, hooks=[hook])
        # Stopped after the first misses; closed again at the end of the build.
        self.assertEqual(closed, [True, False])
        self.assertEqual(used, [False] * (PAGES + 1))

    @tempdir(files=_docs())
    def test_unknown_extension_converts_here(self, docs_dir):
        with mock.patch("concurrent.futures.ProcessPoolExecutor") as executor:
            self._assert_same(
                docs_dir,
                markdown_extensions=["toc", "mkdocs.tests.structure.prerender_tests"],
            )
        executor.assert_not_called()

    @tempdir(files=_docs())
    def test_falls_back_when_processes_fail(self, docs_dir):
        with mock.patch(
            "concurrent.futures.ProcessPoolExecutor",
            side_effect=OSError("no processes"),
        ):
            self._assert_same(docs_dir)

    def test_worker_count(self):
        with (
            mock.patch.object(prerender, "MIN_PAGES", 64),
            mock.patch.object(prerender, "_cpu_count", return_value=16),
        ):
            for jobs, pages, expected in [
                (None, 1000, 0),
                (1, 1000, 0),
                (0, 10, 0),
                (0, 1000, prerender.MAX_AUTO_JOBS),
                (3, 1000, 3),
                (32, 100, 13),  # One chunk of pages each at most.
            ]:
                with self.subTest(jobs=jobs, pages=pages):
                    with mock.patch.object(prerender, "jobs", jobs):
                        self.assertEqual(prerender.worker_count(pages), expected)


def makeExtension(**kwargs):
    import markdown

    class Unknown(markdown.Extension):
        def extendMarkdown(self, md):
            pass

    return Unknown(**kwargs)


class SearchTextTests(unittest.TestCase):
    def test_same_entries(self):
        from mkdocs.contrib.search import search_index
        from mkdocs.structure.toc import get_toc

        content = (
            '<p>Intro\u00a0text  </p>\n<h2 id="a">A <code>x</code></h2>\n'
            '<p>One\n\ttwo</p><h3 id="b">B</h3><p>Three</p><h2>No id</h2><p>x</p>'
        )
        toc = get_toc(
            [
                {
                    "level": 2,
                    "id": "a",
                    "name": "A x",
                    "children": [{"level": 3, "id": "b", "name": "B", "children": []}],
                }
            ]
        )
        page = mock.Mock(url="page/", title="<b>Page</b>", toc=toc, content=content)
        for indexing in ("full", "sections"):
            with self.subTest(indexing=indexing):
                plain = search_index.SearchIndex(indexing=indexing)
                plain._add_entries_for_page(page)
                fast = search_index.SearchIndex(indexing=indexing)
                with mock.patch.dict(
                    prerender.search_texts,
                    {content: search_index._page_texts(content)},
                ):
                    fast._add_entries_for_page(page)
                    self.assertNotIn(content, prerender.search_texts)
                self.assertEqual(fast._entries, plain._entries)
