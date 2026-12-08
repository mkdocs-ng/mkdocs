#!/usr/bin/env python

import os
import unittest

from mkdocs.commands import build
from mkdocs.contrib.llms_txt import markdown_path
from mkdocs.structure.files import File
from mkdocs.structure.pages import Page
from mkdocs.tests.base import PathAssertionMixin, dedent, load_config, tempdir

DOCS = {
    "index.md": "---\ndescription: Start here.\n---\n# Welcome\n\nSee [install](guide/install.md).\n",
    "guide/install.md": "Install with `pip`.\n\nBack [home](../index.md).\n",
    "guide/advanced.md": "# Advanced [beta]\n\nText.\n",
    "draft.md": "# Draft\n",
}
NAV = [
    {"Home": "index.md"},
    {
        "Guide": [
            {"Installation": "guide/install.md"},
            {"More": ["guide/advanced.md"]},
        ]
    },
    {"External": "https://example.org/"},
]


def _read(site_dir, path):
    with open(os.path.join(site_dir, path), encoding="utf-8") as f:
        return f.read()


class LlmsTxtPluginTests(PathAssertionMixin, unittest.TestCase):
    @tempdir(files=DOCS)
    @tempdir()
    def test_build(self, site_dir, docs_dir):
        cfg = load_config(
            docs_dir=docs_dir,
            site_dir=site_dir,
            site_description="A demo site.",
            nav=NAV,
            draft_docs="draft.md",
            plugins=["llms_txt"],
        )
        build.build(cfg)

        self.assertEqual(
            _read(site_dir, "llms.txt"),
            dedent(
                r"""
                # Example

                > A demo site.

                ## Pages

                - [Home](index.md): Start here.

                ## Guide

                - [Installation](guide/install.md)

                ## Guide / More

                - [Advanced \[beta\]](guide/advanced.md)
                """
            )
            + "\n",
        )
        # Front matter is stripped, and relative links still work.
        self.assertEqual(
            _read(site_dir, "index.md"),
            "# Welcome\n\nSee [install](guide/install.md).\n",
        )
        # A page without a heading of its own gets its title.
        self.assertEqual(
            _read(site_dir, "guide/install.md"),
            "# Installation\n\nInstall with `pip`.\n\nBack [home](../index.md).\n",
        )
        self.assertPathIsFile(site_dir, "guide/advanced.md")
        self.assertPathNotExists(site_dir, "draft.md")
        self.assertPathNotExists(site_dir, "llms-full.txt")

    @tempdir(files=DOCS)
    @tempdir()
    def test_build_full_output(self, site_dir, docs_dir):
        cfg = load_config(
            docs_dir=docs_dir,
            site_dir=site_dir,
            nav=NAV,
            draft_docs="draft.md",
            plugins={"llms_txt": {"full_output": True}},
        )
        build.build(cfg)

        self.assertEqual(
            _read(site_dir, "llms-full.txt"),
            dedent(
                """
                # Example

                # Welcome

                See [install](guide/install.md).

                # Installation

                Install with `pip`.

                Back [home](../index.md).

                # Advanced [beta]

                Text.
                """
            )
            + "\n",
        )

    @tempdir(files={"index.md": "# Home\n", "my page.md": "# My page\n"})
    @tempdir()
    def test_build_site_url(self, site_dir, docs_dir):
        cfg = load_config(
            docs_dir=docs_dir,
            site_dir=site_dir,
            site_url="https://example.com/docs/",
            plugins=["llms_txt"],
        )
        build.build(cfg)

        self.assertEqual(
            _read(site_dir, "llms.txt"),
            dedent(
                """
                # Example

                ## Pages

                - [Home](https://example.com/docs/index.md)
                - [My page](https://example.com/docs/my%20page.md)
                """
            )
            + "\n",
        )
        self.assertPathIsFile(site_dir, "my page.md")

    @tempdir(
        files={
            "index.md": "# Home\n\nRead [llms.txt](llms.txt).\n",
            "blog/post.md": "---\ndescription: News.\n---\n# A post\n",
        }
    )
    @tempdir()
    def test_build_pages_not_in_nav(self, site_dir, docs_dir):
        cfg = load_config(
            docs_dir=docs_dir,
            site_dir=site_dir,
            nav=["index.md"],
            not_in_nav="blog/",
            strict=True,
            plugins=["llms_txt"],
        )
        # Linking to llms.txt from a page is not reported as a broken link.
        with self.assertNoLogs("mkdocs", level="WARNING"):
            build.build(cfg)

        self.assertEqual(
            _read(site_dir, "llms.txt"),
            dedent(
                """
                # Example

                ## Pages

                - [Home](index.md)

                ## Other pages

                - [A post](blog/post.md): News.
                """
            )
            + "\n",
        )
        self.assertPathIsFile(site_dir, "blog/post.md")

    def test_markdown_path(self):
        cfg = load_config()
        for src_uri, expected in [
            ("index.md", "index.md"),
            ("foo/bar.md", "foo/bar.md"),
            ("foo/bar.markdown", "foo/bar.md"),
            ("README.md", "README.md"),
        ]:
            with self.subTest(src_uri):
                file = File(
                    src_uri, cfg.docs_dir, cfg.site_dir, use_directory_urls=True
                )
                self.assertEqual(markdown_path(Page(None, file, cfg)), expected)


API_HTML = """
<h2 id="api">API</h2>
<div class="doc doc-object doc-module">
<h2 id="pkg" class="doc doc-heading"><code>pkg</code><a class="headerlink" href="#pkg">&para;</a></h2>
<div class="doc doc-contents first">
<p>The <em>package</em>, see <a href="https://example.org/">docs</a>.</p>
<p><span class="doc-section-title">Parameters:</span></p>
<table><thead><tr><th>Name</th><th>Description</th></tr></thead>
<tbody><tr><td><code>a</code></td><td><div class="doc-md-description"><p>One | two.</p></div></td></tr></tbody></table>
<details class="mkdocstrings-source"><summary>Source code</summary><pre><code>def f(): ...</code></pre></details>
<div class="doc doc-object doc-function">
<h3 id="pkg.f" class="doc doc-heading"><code>f()</code></h3>
<div class="language-pycon highlight"><pre><span></span><code>&gt;&gt;&gt; f()
1</code></pre></div>
<ul><li>First</li><li>Second<ul><li>Nested</li></ul></li></ul>
</div>
</div>
</div>
<p>Between.</p>
<div class="doc doc-object doc-function"><div class="doc doc-contents"><p>Just <strong>g</strong>.</p></div></div>
"""


class GeneratedContentTests(unittest.TestCase):
    def test_expand(self):
        from mkdocs.contrib.llms_txt import expand_generated

        markdown = dedent(
            """
            ## API

            ```md
            ::: not.a.block
            ```

            ::: pkg
                options:
                  show_root_heading: true

            Between.

            ::: pkg.g
            """
        )
        self.assertEqual(
            expand_generated(markdown, API_HTML),
            dedent(
                """
                ## API

                ```md
                ::: not.a.block
                ```

                ## `pkg`

                The *package*, see [docs](https://example.org/).

                **Parameters:**

                | Name | Description |
                | --- | --- |
                | `a` | One \\| two. |

                ### `f()`

                ```pycon
                >>> f()
                1
                ```

                - First
                - Second
                    - Nested

                Between.

                Just **g**.
                """
            ),
        )

    def test_expand_in_block_quote(self):
        from mkdocs.contrib.llms_txt import expand_generated

        html = '<blockquote><div class="doc doc-object"><h4><code>Event</code></h4><p>A.</p><p>B.</p></div></blockquote>'
        markdown = "> Intro.\n>\n> #### ::: pkg.Event\n>     options:\n>       x: 1\n\nAfter.\n"
        self.assertEqual(
            expand_generated(markdown, html),
            "> Intro.\n>\n> #### `Event`\n>\n> A.\n>\n> B.\n\nAfter.\n",
        )

    def test_mismatch_keeps_source(self):
        from mkdocs.contrib.llms_txt import expand_generated

        markdown = "::: pkg\n\n::: pkg.g\n\n::: pkg.h\n"
        self.assertEqual(expand_generated(markdown, API_HTML), markdown)
        self.assertEqual(expand_generated("No blocks.\n", API_HTML), "No blocks.\n")

    @tempdir(files={"index.md": "# Home\n\n::: pkg\n"})
    @tempdir()
    def test_build_uses_rendered_content(self, site_dir, docs_dir):
        cfg = load_config(docs_dir=docs_dir, site_dir=site_dir, plugins=["llms_txt"])

        def render(html, page, **kwargs):
            # Stands in for an extension such as mkdocstrings.
            return html.replace(
                "<p>::: pkg</p>",
                '<div class="doc doc-object"><h2><code>pkg</code></h2><p>Docs.</p></div>',
            )

        cfg.plugins.events["page_content"].insert(0, render)
        build.build(cfg)
        self.assertEqual(_read(site_dir, "index.md"), "# Home\n\n## `pkg`\n\nDocs.\n")


class HeadLinkTests(unittest.TestCase):
    @tempdir(files={"index.md": "# Home\n", "guide/install.md": "# Install\n"})
    @tempdir()
    def test_links_in_head(self, site_dir, docs_dir):
        cfg = load_config(
            docs_dir=docs_dir,
            site_dir=site_dir,
            theme={"name": "mkdocs", "copy_markdown": True},
            plugins=["llms_txt"],
        )
        build.build(cfg)
        html = _read(site_dir, "guide/install/index.html")
        self.assertIn(
            '<link rel="alternate" type="text/markdown" href="../install.md">', html
        )
        self.assertIn(
            '<link rel="alternate" type="text/plain" href="../../llms.txt" title="llms.txt">',
            html,
        )
        # The theme's "Copy as Markdown" link.
        self.assertIn('href="../install.md" class="nav-link" data-copy-markdown', html)

    @tempdir(files={"index.md": "# Home\n"})
    @tempdir()
    def test_no_copy_link_by_default(self, site_dir, docs_dir):
        for theme in "mkdocs", "readthedocs":
            cfg = load_config(
                docs_dir=docs_dir, site_dir=site_dir, theme=theme, plugins=["llms_txt"]
            )
            build.build(cfg)
            self.assertNotIn("data-copy-markdown", _read(site_dir, "index.html"))

    def test_keeps_theme_links(self):
        from mkdocs.contrib.llms_txt import _has_alternate

        html = '<head><link rel="alternate" type="text/markdown" href="a.md"></head><body></body>'
        self.assertTrue(_has_alternate(html, "text/markdown"))
        self.assertFalse(_has_alternate(html, "text/plain"))
        # Only links in the head count.
        self.assertFalse(
            _has_alternate(
                '<head></head><link rel="alternate" type="text/plain">', "text/plain"
            )
        )
