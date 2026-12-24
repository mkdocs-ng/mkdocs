#!/usr/bin/env python

import copy
import sys
import unittest

from mkdocs.exceptions import BuildError
from mkdocs.structure.files import File, Files, set_exclusions
from mkdocs.structure.nav import (
    Link,
    PageAlias,
    Section,
    _data_to_navigation,
    _get_by_type,
    get_navigation,
    set_section_titles_from_index_pages,
)
from mkdocs.structure.pages import Page
from mkdocs.tests.base import dedent, load_config


class SiteNavigationTests(unittest.TestCase):
    maxDiff = None

    def test_simple_nav(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"About": "about.md"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Page(title='About', url='/about/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File(
                list(item.values())[0],
                cfg.docs_dir,
                cfg.site_dir,
                cfg.use_directory_urls,
            )
            for item in nav_cfg
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 2)
        self.assertEqual(len(site_navigation.pages), 2)
        self.assertEqual(repr(site_navigation.homepage), "Page(title='Home', url='/')")

    def test_nav_no_directory_urls(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"About": "about.md"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/index.html')
            Page(title='About', url='/about.html')
            """
        )
        cfg = load_config(
            nav=nav_cfg, use_directory_urls=False, site_url="http://example.com/"
        )
        fs = [
            File(
                list(item.values())[0],
                cfg.docs_dir,
                cfg.site_dir,
                cfg.use_directory_urls,
            )
            for item in nav_cfg
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 2)
        self.assertEqual(len(site_navigation.pages), 2)
        self.assertEqual(
            repr(site_navigation.homepage), "Page(title='Home', url='/index.html')"
        )

    def test_nav_missing_page(self):
        nav_cfg = [
            {"Home": "index.md"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
            File(
                "page_not_in_nav.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls
            ),
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 1)
        self.assertEqual(len(site_navigation.pages), 1)
        for file in files:
            self.assertIsInstance(file.page, Page)

    def test_nav_no_title(self):
        nav_cfg = [
            "index.md",
            {"About": "about.md"},
        ]
        expected = dedent(
            """
            Page(title=[blank], url='/')
            Page(title='About', url='/about/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File(nav_cfg[0], cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
            File(
                nav_cfg[1]["About"], cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls
            ),
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 2)
        self.assertEqual(len(site_navigation.pages), 2)

    def test_nav_external_links(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Local": "/local.html"},
            {"External": "http://example.com/external.html"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Link(title='Local', url='/local.html')
            Link(title='External', url='http://example.com/external.html')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        files = Files(fs)
        with self.assertLogs("mkdocs", level="DEBUG") as cm:
            site_navigation = get_navigation(files, cfg)
        self.assertEqual(
            cm.output,
            [
                "INFO:mkdocs.structure.nav:An absolute path to '/local.html' is included in the 'nav' configuration, which presumably points to an external resource.",
                "DEBUG:mkdocs.structure.nav:An external link to 'http://example.com/external.html' is included in the 'nav' configuration.",
            ],
        )
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 1)

    def test_nav_malformed_link(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Broken": "http://[x"},
        ]
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        with self.assertLogs("mkdocs", level="WARNING") as cm:
            site_navigation = get_navigation(Files(fs), cfg)
        self.assertEqual(
            cm.output,
            [
                "WARNING:mkdocs.structure.nav:An invalid URL 'http://[x' is included "
                "in the 'nav' configuration: Invalid IPv6 URL."
            ],
        )
        self.assertEqual(len(site_navigation.items), 2)

    def test_nav_absolute_links_with_validation(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Local page": "/foo/bar.md"},
            {"Local link": "/local.md"},
            {"External": "http://example.com/external.html"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Page(title='Local page', url='/foo/bar/')
            Link(title='Local link', url='/local.md')
            Link(title='External', url='http://example.com/external.html')
            """
        )
        cfg = load_config(
            nav=nav_cfg,
            site_url="http://example.com/",
            validation=dict(nav=dict(absolute_links="relative_to_docs")),
        )
        fs = [
            File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
            File("foo/bar.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
        ]
        files = Files(fs)
        with self.assertLogs("mkdocs", level="DEBUG") as cm:
            site_navigation = get_navigation(files, cfg)
        self.assertEqual(
            cm.output,
            [
                "WARNING:mkdocs.structure.nav:A reference to '/local.md' is included in the 'nav' configuration, which is not found in the documentation files.",
                "DEBUG:mkdocs.structure.nav:An external link to 'http://example.com/external.html' is included in the 'nav' configuration.",
            ],
        )
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 4)
        self.assertEqual(len(site_navigation.pages), 2)

    def test_nav_bad_links(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Missing": "missing.html"},
            {"Bad External": "example.com"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Link(title='Missing', url='missing.html')
            Link(title='Bad External', url='example.com')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        files = Files(fs)
        with self.assertLogs("mkdocs") as cm:
            site_navigation = get_navigation(files, cfg)
        self.assertEqual(
            cm.output,
            [
                "WARNING:mkdocs.structure.nav:A reference to 'missing.html' is included in the 'nav' configuration, which is not found in the documentation files.",
                "WARNING:mkdocs.structure.nav:A reference to 'example.com' is included in the 'nav' configuration, which is not found in the documentation files.",
            ],
        )
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 1)

    def test_nav_anchor_links(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Home intro": "index.md#intro"},
            {"Guide section": "guide.md#section"},
            {"Guide section URL": "guide/#section"},
            {"Local section": "/guide.md#section"},
            {"Missing section": "missing.md#section"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Link(title='Home intro', url='./#intro')
            Link(title='Guide section', url='guide/#section')
            Link(title='Guide section URL', url='guide/#section')
            Link(title='Local section', url='guide/#section')
            Link(title='Missing section', url='missing.md#section')
            """
        )
        cfg = load_config(
            nav=nav_cfg,
            site_url="http://example.com/",
            validation=dict(nav=dict(absolute_links="relative_to_docs")),
        )
        fs = [
            File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
            File("guide.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
        ]
        files = Files(fs)
        with self.assertLogs("mkdocs", level="INFO") as cm:
            site_navigation = get_navigation(files, cfg)
        self.assertEqual(
            cm.output,
            [
                'INFO:mkdocs.structure.nav:The following pages exist in the docs directory, but are not included in the "nav" configuration:\n  - guide.md',
                "WARNING:mkdocs.structure.nav:A reference to 'missing.md#section' is included in the 'nav' configuration, which is not found in the documentation files.",
            ],
        )
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.pages), 1)

    def test_nav_anchor_links_no_directory_urls(self):
        nav_cfg = [
            {"Guide": "guide.md"},
            {"Guide section": "guide.md#section"},
            {"Guide section URL": "guide.html#section"},
            {"Wrong URL": "guide/#section"},
        ]
        expected = dedent(
            """
            Page(title='Guide', url='/guide.html')
            Link(title='Guide section', url='guide.html#section')
            Link(title='Guide section URL', url='guide.html#section')
            Link(title='Wrong URL', url='guide/#section')
            """
        )
        cfg = load_config(
            nav=nav_cfg, use_directory_urls=False, site_url="http://example.com/"
        )
        fs = [File("guide.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        files = Files(fs)
        with self.assertLogs("mkdocs") as cm:
            site_navigation = get_navigation(files, cfg)
        self.assertEqual(
            cm.output,
            [
                "WARNING:mkdocs.structure.nav:A reference to 'guide/#section' is included in the 'nav' configuration, which is not found in the documentation files.",
            ],
        )
        self.assertEqual(str(site_navigation).strip(), expected)

    def test_indented_nav(self):
        nav_cfg = [
            {"Home": "index.md"},
            {
                "API Guide": [
                    {"Running": "api-guide/running.md"},
                    {"Testing": "api-guide/testing.md"},
                    {"Debugging": "api-guide/debugging.md"},
                    {
                        "Advanced": [
                            {"Part 1": "api-guide/advanced/part-1.md"},
                        ]
                    },
                ]
            },
            {
                "About": [
                    {"Release notes": "about/release-notes.md"},
                    {"License": "/license.html"},
                ]
            },
            {"External": "https://example.com/"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Section(title='API Guide')
                Page(title='Running', url='/api-guide/running/')
                Page(title='Testing', url='/api-guide/testing/')
                Page(title='Debugging', url='/api-guide/debugging/')
                Section(title='Advanced')
                    Page(title='Part 1', url='/api-guide/advanced/part-1/')
            Section(title='About')
                Page(title='Release notes', url='/about/release-notes/')
                Link(title='License', url='/license.html')
            Link(title='External', url='https://example.com/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            "index.md",
            "api-guide/running.md",
            "api-guide/testing.md",
            "api-guide/debugging.md",
            "api-guide/advanced/part-1.md",
            "about/release-notes.md",
        ]
        files = Files(
            [File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls) for s in fs]
        )
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 4)
        self.assertEqual(len(site_navigation.pages), 6)
        self.assertEqual(repr(site_navigation.homepage), "Page(title='Home', url='/')")
        self.assertIsNone(site_navigation.items[0].parent)
        self.assertEqual(site_navigation.items[0].ancestors, [])
        self.assertIsNone(site_navigation.items[1].parent)
        self.assertEqual(site_navigation.items[1].ancestors, [])
        self.assertEqual(len(site_navigation.items[1].children), 4)
        self.assertEqual(
            repr(site_navigation.items[1].children[0].parent),
            "Section(title='API Guide')",
        )
        self.assertEqual(
            site_navigation.items[1].children[0].ancestors, [site_navigation.items[1]]
        )
        self.assertEqual(
            repr(site_navigation.items[1].children[1].parent),
            "Section(title='API Guide')",
        )
        self.assertEqual(
            site_navigation.items[1].children[1].ancestors, [site_navigation.items[1]]
        )
        self.assertEqual(
            repr(site_navigation.items[1].children[2].parent),
            "Section(title='API Guide')",
        )
        self.assertEqual(
            site_navigation.items[1].children[2].ancestors, [site_navigation.items[1]]
        )
        self.assertEqual(
            repr(site_navigation.items[1].children[3].parent),
            "Section(title='API Guide')",
        )
        self.assertEqual(
            site_navigation.items[1].children[3].ancestors, [site_navigation.items[1]]
        )
        self.assertEqual(len(site_navigation.items[1].children[3].children), 1)
        self.assertEqual(
            repr(site_navigation.items[1].children[3].children[0].parent),
            "Section(title='Advanced')",
        )
        self.assertEqual(
            site_navigation.items[1].children[3].children[0].ancestors,
            [site_navigation.items[1].children[3], site_navigation.items[1]],
        )
        self.assertIsNone(site_navigation.items[2].parent)
        self.assertEqual(len(site_navigation.items[2].children), 2)
        self.assertEqual(
            repr(site_navigation.items[2].children[0].parent), "Section(title='About')"
        )
        self.assertEqual(
            site_navigation.items[2].children[0].ancestors, [site_navigation.items[2]]
        )
        self.assertEqual(
            repr(site_navigation.items[2].children[1].parent), "Section(title='About')"
        )
        self.assertEqual(
            site_navigation.items[2].children[1].ancestors, [site_navigation.items[2]]
        )
        self.assertIsNone(site_navigation.items[3].parent)
        self.assertEqual(site_navigation.items[3].ancestors, [])
        self.assertIsNone(site_navigation.items[3].children)

    def test_nested_ungrouped_nav(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Contact": "about/contact.md"},
            {"License Title": "about/sub/license.md"},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Page(title='Contact', url='/about/contact/')
            Page(title='License Title', url='/about/sub/license/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File(
                list(item.values())[0],
                cfg.docs_dir,
                cfg.site_dir,
                cfg.use_directory_urls,
            )
            for item in nav_cfg
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 3)

    def test_nested_ungrouped_nav_no_titles(self):
        nav_cfg = [
            "index.md",
            "about/contact.md",
            "about/sub/license.md",
        ]
        expected = dedent(
            """
            Page(title=[blank], url='/')
            Page(title=[blank], url='/about/contact/')
            Page(title=[blank], url='/about/sub/license/')
            """
        )

        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File(item, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)
            for item in nav_cfg
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 3)
        self.assertEqual(repr(site_navigation.homepage), "Page(title=[blank], url='/')")

    @unittest.skipUnless(sys.platform.startswith("win"), "requires Windows")
    def test_nested_ungrouped_no_titles_windows(self):
        nav_cfg = [
            "index.md",
            "about\\contact.md",
            "about\\sub\\license.md",
        ]
        expected = dedent(
            """
            Page(title=[blank], url='/')
            Page(title=[blank], url='/about/contact/')
            Page(title=[blank], url='/about/sub/license/')
            """
        )

        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File(item, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)
            for item in nav_cfg
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 3)

    def test_nav_from_files(self):
        expected = dedent(
            """
            Page(title=[blank], url='/')
            Page(title=[blank], url='/about/')
            """
        )
        cfg = load_config(site_url="http://example.com/")
        fs = [
            File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
            File("about.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls),
        ]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 2)
        self.assertEqual(len(site_navigation.pages), 2)
        self.assertEqual(repr(site_navigation.homepage), "Page(title=[blank], url='/')")

    def test_nav_from_nested_files(self):
        expected = dedent(
            """
            Page(title=[blank], url='/')
            Section(title='About')
                Page(title=[blank], url='/about/license/')
                Page(title=[blank], url='/about/release-notes/')
            Section(title='Api guide')
                Page(title=[blank], url='/api-guide/debugging/')
                Page(title=[blank], url='/api-guide/running/')
                Page(title=[blank], url='/api-guide/testing/')
                Section(title='Advanced')
                    Page(title=[blank], url='/api-guide/advanced/part-1/')
            """
        )
        cfg = load_config(site_url="http://example.com/")
        fs = [
            "index.md",
            "about/license.md",
            "about/release-notes.md",
            "api-guide/debugging.md",
            "api-guide/running.md",
            "api-guide/testing.md",
            "api-guide/advanced/part-1.md",
        ]
        files = Files(
            [File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls) for s in fs]
        )
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 7)
        self.assertEqual(repr(site_navigation.homepage), "Page(title=[blank], url='/')")

    def test_nav_with_exclusion(self):
        expected = dedent(
            """
            Page(title=[blank], url='index.html')
            Section(title='About')
                Page(title=[blank], url='about/license.html')
                Page(title=[blank], url='about/release-notes.html')
            Section(title='Api guide')
                Page(title=[blank], url='api-guide/running.html')
                Page(title=[blank], url='api-guide/testing.html')
            """
        )
        cfg = load_config(use_directory_urls=False, not_in_nav="*ging.md\n/foo.md\n")
        fs = [
            "index.md",
            "foo.md",
            "about/license.md",
            "about/release-notes.md",
            "api-guide/debugging.md",
            "api-guide/running.md",
            "api-guide/testing.md",
        ]
        files = Files(
            [File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls) for s in fs]
        )
        set_exclusions(files, cfg)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 3)
        self.assertEqual(len(site_navigation.pages), 5)

    def test_nav_page_subclass(self):
        class PageSubclass(Page):
            pass

        nav_cfg = [
            {"Home": "index.md"},
            {"About": "about.md"},
        ]
        expected = dedent(
            """
            PageSubclass(title=[blank], url='/')
            PageSubclass(title=[blank], url='/about/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            File(
                list(item.values())[0],
                cfg.docs_dir,
                cfg.site_dir,
                cfg.use_directory_urls,
            )
            for item in nav_cfg
        ]
        files = Files(fs)
        for file in files:
            PageSubclass(None, file, cfg)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(len(site_navigation.items), 2)
        self.assertEqual(len(site_navigation.pages), 2)
        self.assertEqual(
            repr(site_navigation.homepage), "PageSubclass(title=[blank], url='/')"
        )

    def test_nav_duplicate_page(self):
        nav_cfg = [
            {"Home": "index.md"},
            {"Main Dishes": "cuisine.md"},
            {"About": "about.md"},
            {"Desserts": [{"French Desserts": "cuisine.md"}, "cuisine.md"]},
        ]
        expected = dedent(
            """
            Page(title='Home', url='/')
            Page(title='Main Dishes', url='/cuisine/')
            Page(title='About', url='/about/')
            Section(title='Desserts')
                PageAlias(title='French Desserts', url='/cuisine/')
                PageAlias(title='Main Dishes', url='/cuisine/')
            """
        )
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = ["index.md", "cuisine.md", "about.md"]
        files = Files(
            [File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls) for s in fs]
        )
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), expected)

        page = site_navigation.items[1]
        section = site_navigation.items[3]
        alias, untitled_alias = section.children
        self.assertIs(files.get_file_from_path("cuisine.md").page, page)
        self.assertIsInstance(alias, PageAlias)
        self.assertIs(alias.page, page)
        self.assertTrue(alias.is_page)
        self.assertFalse(alias.is_section)
        self.assertFalse(alias.is_link)
        self.assertEqual(alias.url, page.url)
        self.assertIsNone(alias.children)
        # Each entry keeps its own parent.
        self.assertIsNone(page.parent)
        self.assertIs(alias.parent, section)
        self.assertIs(untitled_alias.parent, section)

        # The page is listed once, so previous/next links stay linear.
        self.assertEqual(
            [p.title for p in site_navigation.pages], ["Home", "Main Dishes", "About"]
        )
        self.assertIs(page.next_page, site_navigation.pages[2])
        self.assertIsNone(site_navigation.pages[2].next_page)

        # The alias follows the page's active state.
        page.active = True
        self.assertTrue(alias.active)
        page.active = False
        self.assertFalse(alias.active)

    def test_nav_duplicate_page_copy(self):
        nav_cfg = [
            {"First": "page.md"},
            {"Second": "page.md"},
        ]
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        files = Files(
            [File("page.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        )
        site_navigation = get_navigation(files, cfg)

        for copy_func in (copy.copy, copy.deepcopy):
            with self.subTest(copy_func=copy_func.__name__):
                alias = copy_func(site_navigation.items[1])
                self.assertIsInstance(alias, PageAlias)
                self.assertEqual(alias.title, "Second")
                self.assertEqual(alias.url, "page/")
        nav_copy = copy.deepcopy(site_navigation)
        self.assertIs(nav_copy.items[1].page, nav_copy.items[0])

    def test_nav_duplicate_page_subclass(self):
        class PageSubclass(Page):
            pass

        nav_cfg = [
            {"First": "page.md"},
            {"Second": "page.md"},
        ]
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        files = Files(
            [File("page.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        )
        page = PageSubclass(None, files.get_file_from_path("page.md"), cfg)
        site_navigation = get_navigation(files, cfg)

        first, second = site_navigation.items
        self.assertIs(first, page)
        self.assertIsInstance(second, PageAlias)
        self.assertIs(second.page, page)
        self.assertEqual(second.title, "Second")
        self.assertEqual(site_navigation.pages, [page])

    def test_data_to_navigation_without_seen(self):
        # The blog plugin of Material for MkDocs builds post links this way.
        items = _data_to_navigation(
            [{"Example": "https://example.com/"}, {"Section": [{"Docs": "docs.md"}]}],
            Files([]),
            None,
        )
        link, section = items
        self.assertIsInstance(link, Link)
        self.assertEqual(link.url, "https://example.com/")
        self.assertIsInstance(section, Section)
        self.assertEqual(section.children[0].url, "docs.md")

    def test_active(self):
        nav_cfg = [
            {"Home": "index.md"},
            {
                "API Guide": [
                    {"Running": "api-guide/running.md"},
                    {"Testing": "api-guide/testing.md"},
                    {"Debugging": "api-guide/debugging.md"},
                    {
                        "Advanced": [
                            {"Part 1": "api-guide/advanced/part-1.md"},
                        ]
                    },
                ]
            },
            {
                "About": [
                    {"Release notes": "about/release-notes.md"},
                    {"License": "about/license.md"},
                ]
            },
        ]
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [
            "index.md",
            "api-guide/running.md",
            "api-guide/testing.md",
            "api-guide/debugging.md",
            "api-guide/advanced/part-1.md",
            "about/release-notes.md",
            "about/license.md",
        ]
        files = Files(
            [File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls) for s in fs]
        )
        site_navigation = get_navigation(files, cfg)
        # Confirm nothing is active
        self.assertTrue(all(page.active is False for page in site_navigation.pages))
        self.assertTrue(all(item.active is False for item in site_navigation.items))
        # Activate
        site_navigation.items[1].children[3].children[0].active = True
        # Confirm ancestors are activated
        self.assertTrue(site_navigation.items[1].children[3].children[0].active)
        self.assertTrue(site_navigation.items[1].children[3].active)
        self.assertTrue(site_navigation.items[1].active)
        # Confirm non-ancestors are not activated
        self.assertFalse(site_navigation.items[0].active)
        self.assertFalse(site_navigation.items[1].children[0].active)
        self.assertFalse(site_navigation.items[1].children[1].active)
        self.assertFalse(site_navigation.items[1].children[2].active)
        self.assertFalse(site_navigation.items[2].active)
        self.assertFalse(site_navigation.items[2].children[0].active)
        self.assertFalse(site_navigation.items[2].children[1].active)
        # Deactivate
        site_navigation.items[1].children[3].children[0].active = False
        # Confirm ancestors are deactivated
        self.assertFalse(site_navigation.items[1].children[3].children[0].active)
        self.assertFalse(site_navigation.items[1].children[3].active)
        self.assertFalse(site_navigation.items[1].active)

    def test_get_by_type_nested_sections(self):
        nav_cfg = [
            {
                "Section 1": [
                    {
                        "Section 2": [
                            {"Page": "page.md"},
                        ]
                    },
                ]
            },
        ]
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        fs = [File("page.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        files = Files(fs)
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(len(_get_by_type(site_navigation, Section)), 2)

    def test_smart_section_titles_from_index_pages(self):
        """Section titles use index page titles instead of directory names."""
        cfg = load_config(site_url="http://example.com/")
        fs = [
            "index.md",
            "about/index.md",
            "about/license.md",
            "api-guide/index.md",
            "api-guide/running.md",
        ]
        files = Files(
            [File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls) for s in fs]
        )
        site_navigation = get_navigation(files, cfg)

        # Before update: sections use directory names
        about_section = site_navigation.items[1]
        api_section = site_navigation.items[2]
        self.assertEqual(about_section.title, "About")
        self.assertEqual(api_section.title, "Api guide")

        # Set titles on index pages (as if they were read/rendered)
        about_section.children[0].title = "About This Project"
        api_section.children[0].title = "API Reference"

        set_section_titles_from_index_pages(site_navigation.items)

        self.assertEqual(about_section.title, "About This Project")
        self.assertEqual(api_section.title, "API Reference")

    def test_nav_set_to_a_single_page(self):
        # Validation requires a list, but a plugin may set `nav` to a single path.
        cfg = load_config(site_url="http://example.com/")
        cfg["nav"] = "index.md"
        files = Files(
            [File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)]
        )
        site_navigation = get_navigation(files, cfg)
        self.assertEqual(str(site_navigation).strip(), "Page(title=[blank], url='/')")
        self.assertEqual(len(site_navigation.items), 1)
        self.assertEqual(len(site_navigation.pages), 1)

    def test_nav_references_excluded_file(self):
        nav_cfg = [{"Home": "index.md"}, {"Draft": "draft.md"}]
        cfg = load_config(
            nav=nav_cfg, site_url="http://example.com/", exclude_docs="draft.md"
        )
        files = Files(
            [
                File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)
                for s in ("index.md", "draft.md")
            ]
        )
        set_exclusions(files, cfg)
        with self.assertLogs("mkdocs", level="INFO") as cm:
            get_navigation(files, cfg)
        self.assertEqual(
            cm.output,
            [
                (
                    "INFO:mkdocs.structure.nav:A reference to 'draft.md' is included in the "
                    "'nav' configuration, but this file is excluded from the built site."
                )
            ],
        )

    def _nav_with_drafts_and_exclusions(self, inclusion):
        nav_cfg = [
            {"Home": "index.md"},
            {"Draft": "draft.md"},
            {"Gone": "gone.md"},
            {"Again": "draft.md"},
            {"Drafts": ["wip/a.md", "wip/b.md"]},
            {"Mixed": ["wip/a.md", "about.md"]},
        ]
        cfg = load_config(
            nav=nav_cfg,
            site_url="http://example.com/",
            exclude_docs="gone.md",
            draft_docs="draft.md\nwip/",
        )
        files = Files(
            [
                File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)
                for s in (
                    "index.md",
                    "draft.md",
                    "gone.md",
                    "about.md",
                    "wip/a.md",
                    "wip/b.md",
                )
            ]
        )
        set_exclusions(files, cfg)
        with self.assertLogs("mkdocs", level="INFO"):
            return get_navigation(files, cfg, inclusion=inclusion)

    def test_nav_leaves_out_pages_not_built(self):
        from mkdocs.structure.files import InclusionLevel

        site_navigation = self._nav_with_drafts_and_exclusions(
            InclusionLevel.is_included
        )
        expected = dedent(
            """
            Page(title='Home', url='/')
            Section(title='Mixed')
                Page(title=[blank], url='/about/')
            """
        )
        self.assertEqual(str(site_navigation).strip(), expected)
        self.assertEqual(
            [p.file.src_uri for p in site_navigation.pages], ["index.md", "about.md"]
        )

    def test_nav_keeps_drafts_during_serve(self):
        from mkdocs.structure.files import InclusionLevel

        site_navigation = self._nav_with_drafts_and_exclusions(
            InclusionLevel.is_in_serve
        )
        expected = dedent(
            """
            Page(title='Home', url='/')
            Page(title='Draft', url='/draft/')
            PageAlias(title='Again', url='/draft/')
            Section(title='Drafts')
                Page(title=[blank], url='/wip/a/')
                Page(title=[blank], url='/wip/b/')
            Section(title='Mixed')
                PageAlias(title=[blank], url='/wip/a/')
                Page(title=[blank], url='/about/')
            """
        )
        self.assertEqual(str(site_navigation).strip(), expected)

    def test_nav_readme_replaced_by_index(self):
        nav_cfg = ["README.md", {"Guide": "guide/README.md"}, "api/README.md"]
        cfg = load_config(nav=nav_cfg, site_url="http://example.com/")
        files = Files(
            [
                File(s, cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)
                for s in ("index.md", "guide/index.md", "api/index.html")
            ]
        )
        with self.assertNoLogs("mkdocs", level="WARNING"):
            site_navigation = get_navigation(files, cfg)
        expected = dedent(
            """
            Page(title=[blank], url='/')
            Page(title='Guide', url='/guide/')
            Link(title='Api', url='api/')
            """
        )
        self.assertEqual(str(site_navigation).strip(), expected)

    def test_nav_file_page_set_to_other_type(self):
        cfg = load_config(nav=[{"Home": "index.md"}], site_url="http://example.com/")
        file = File("index.md", cfg.docs_dir, cfg.site_dir, cfg.use_directory_urls)
        file.page = "not a page"
        with self.assertRaisesRegex(
            BuildError, "A plugin has set File.page to a type other than Page."
        ):
            get_navigation(Files([file]), cfg)
