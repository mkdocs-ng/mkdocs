---
description: "Move a ProperDocs site to MkDocs NG: swap the package, rename properdocs.yml to mkdocs.yml and run mkdocs. With the docs of the holidays library as a worked example."
---

# Migrating from ProperDocs

Move a ProperDocs site to MkDocs NG, with the docs of the `holidays` library
as a worked example.

---

[ProperDocs] and MkDocs NG are both forks of MkDocs 1.6.1. ProperDocs renamed
the package, the command, the configuration file and the theme packages to
`properdocs`. MkDocs NG kept the original names: the `mkdocs` command,
`mkdocs.yml`, `import mkdocs` and the built-in themes. Moving from ProperDocs
to MkDocs NG mostly means undoing those renames. Your Markdown, navigation and
plugins stay as they are.

The docs of the `holidays` library moved from ProperDocs to MkDocs NG in
December 2026, in [pull request #4537][holidays-pr]. It gives as reasons that
ProperDocs has had no release since 1.6.7 in March 2026, while MkDocs NG is
maintained, and that MkDocs NG restores the standard `mkdocs` command and
`mkdocs.yml` and includes the `readthedocs` theme. Its own benchmark measured
9.7 s with MkDocs NG against 10.7 s with ProperDocs under WSL; see
[the example](#example-the-holidays-library) for the details.

Facts on this page were checked on 2026-12-21. If something here is wrong or
out of date, please [open an issue].

## Side by side

&nbsp; | ProperDocs | MkDocs NG
--- | --- | ---
PyPI package | `properdocs` | `mkdocs-ng`
Command | `properdocs` | `mkdocs`
Configuration file | `properdocs.yml`, falls back to `mkdocs.yml` | `mkdocs.yml`
`mkdocs` and `readthedocs` themes | Separate packages: `properdocs-theme-mkdocs`, `properdocs-theme-readthedocs` | Included
Plugins | `mkdocs.plugins` and `properdocs.plugins` entry points | `mkdocs.plugins` entry points
Python | 3.9 or newer | 3.10 to 3.15
Releases | 3 (1.6.5 to 1.6.7), all in March 2026 | <!-- release-count --> since April 2026, the latest <!-- latest-release -->

ProperDocs' latest release is 1.6.7, from 2026-03-20. The latest commit on
its main branch is from 2026-10-23. Its three most recent pull requests
([#84], [#86], [#87]), opened between 2026-10-22 and 2026-11-28, have not been
merged. Some of its open pull requests have counterparts in MkDocs NG:

ProperDocs pull request | In MkDocs NG
--- | ---
[#46] Strip `#:~:text=` when validating anchor links | 1.11.0: links with a [text fragment] are not reported as missing anchors
[#59] Expose a `page.content_title` attribute | 1.8.0: `page.content_title`
[#60] Allow docs to be in the root directory | 1.11.0: [`docs_dir: .`](configuration.md#docs_dir)
[#86] Custom build steps for Read the Docs | Not needed: Read the Docs' built-in MkDocs build runs MkDocs NG, see [below](#read-the-docs)
[#87] Allow tables to opt out of Bootstrap styling | 1.12.1: the `no-bootstrap-table` class

## Switch

1.  **Swap the packages.** In your requirements, replace `properdocs`,
    `properdocs-theme-mkdocs` and `properdocs-theme-readthedocs` with
    `mkdocs-ng`:

    ```diff
    -properdocs>=1.6.6,<2
    -properdocs-theme-readthedocs>=1.6.5,<2
    +mkdocs-ng>=1.12.1,<2
    ```

    Some plugins, such as `mkdocs-gen-files`, `mkdocs-literate-nav` and
    `mkdocs-redirects`, depend on both `properdocs` and `mkdocs`, so both may
    stay installed. That is fine: the `mkdocs` command runs MkDocs NG, and
    [mike](versioned-docs.md) builds with MkDocs NG too. Check it:

    ```console
    $ mkdocs --version
    mkdocs, version 1.12.1 from /path/to/site-packages/mkdocs_ng/mkdocs (Python 3.13)
    ```

2.  **Rename the configuration file** from `properdocs.yml` to `mkdocs.yml`.
    If you keep the old name, pass it with `-f`, for example
    `mkdocs build -f properdocs.yml`; MkDocs NG reads it the same way.

3.  **Replace the `properdocs` command with `mkdocs`** in your scripts,
    Makefile, CI workflows and `.readthedocs.yaml`:

    ```diff
    -properdocs build -f .properdocs.yml
    +mkdocs build
    ```

4.  **Change `properdocs` names in your own code,** if you have any:

    *   Hooks and local plugins: `from properdocs...` becomes
        `from mkdocs...`. Plugins installed from PyPI need no change: those
        that support ProperDocs also register under `mkdocs.plugins`, which
        MkDocs NG reads.
    *   Theme overrides (`custom_dir`): the `properdocs_version` template
        variable becomes `mkdocs_version`.
    *   Custom CSS or JavaScript for the built-in themes: element ids and
        variables are named as in MkDocs 1.6.1, for example
        `mkdocs-search-query`, `mkdocs_search_modal` and `mkdocs_page_name`
        instead of `properdocs-search-query`, `properdocs_search_modal` and
        `properdocs_page_name`.

5.  **Build with `--strict`**, so that anything that changed shows up as an
    error:

    ```bash
    mkdocs build --strict
    ```

To try MkDocs NG before you change anything, run it once with uv in a
throwaway environment, as described in
[Switching to MkDocs NG](migrating.md#try-it-first), and add
`-f properdocs.yml` if that is your configuration file's name.

### What changes in the built site

Your pages build from the same Markdown with the same plugins, so their
content is the same. These differences come from MkDocs NG itself:

*   The built-in themes serve highlight.js from your site instead of a CDN.
*   Links to other sites get [`rel="external"`](writing-your-docs.md#external-links).
*   The footer of the `readthedocs` theme says "Built with MkDocs" and links
    to MkDocs NG.
*   Element ids and JavaScript variables in the built-in themes are named
    `mkdocs…`, as in step 4.

[Switching to MkDocs NG](migrating.md#what-changes) lists the other
differences from MkDocs 1.6.1, such as the Python 3.10 minimum.

## Read the Docs

Read the Docs' built-in MkDocs build (the `mkdocs:` key in
`.readthedocs.yaml`) runs the `mkdocs` command. Set `configuration` to your
renamed file:

```diff
 mkdocs:
-  configuration: .properdocs.yml
+  configuration: mkdocs.yml
```

With MkDocs NG installed, that command is MkDocs NG. With ProperDocs it is
not ProperDocs, because the `properdocs` package has no `mkdocs` command: the
build runs MkDocs 1.6.1 if Read the Docs or one of your plugins installed it.
The [holidays build logs](#on-read-the-docs) below show this.

## Example: the holidays library

[holidays] is a Python library for country and market holidays. Its
[documentation][holidays-docs] is about 300 pages, built with the
`readthedocs` theme, `mkdocstrings`, `mkdocs-gen-files`,
`mkdocs-literate-nav` and `markdown-include`, and hosted on Read the Docs.
It moved from ProperDocs to MkDocs NG in [pull request #4537][holidays-pr],
merged on 2026-12-13.

### What the pull request changed

8 files, 44 lines added and 44 removed, 51 of them in `uv.lock`:

File | Change
--- | ---
`pyproject.toml` | `properdocs` and `properdocs-theme-readthedocs` replaced with `mkdocs-ng>=1.12,<2`
`.properdocs.yml` | Renamed to `mkdocs.yml`
`Makefile`, `make.cmd` | `properdocs build -f .properdocs.yml` changed to `mkdocs build`, and the same for `serve`
`.readthedocs.yaml` | `configuration: .properdocs.yml` changed to `mkdocs.yml`
`CONTRIBUTING.md`, a docs script | The name ProperDocs changed to MkDocs NG
`uv.lock` | `mkdocs-ng` added; `properdocs-theme-readthedocs` and `babel` removed

The same pull request also made three changes that the switch doesn't need:
a `$schema` comment for editor completion, a fix to `site_description`, and
`min_search_length: 2` for the search plugin, so that two-letter country codes
such as `US` are found.

### Why they switched

In the words of the pull request:

> *   **Active maintenance:** ProperDocs has not released since `1.6.7` (March
>     2026), whereas MkDocs NG is actively maintained with ongoing Python 3.15,
>     security, and performance updates.
> *   **Drop-in ecosystem compatibility:** Restores standard `mkdocs` CLI and
>     `mkdocs.yml` conventions, drops separate `properdocs-theme-readthedocs`
>     (and transitive `babel`) dependencies by using the built-in `readthedocs`
>     theme, and bundles `highlight.js` offline.

### Build time

The pull request reports `make doc` times, 3 runs each after a warm-up, with
CPython 3.15.0b4:

Environment | ProperDocs 1.6.7 | MkDocs NG 1.12.0
--- | --- | ---
WSL | 10.7 s | 9.7 s
Windows | 11.1 s | 10.7 s

On a 4-core Linux machine with Python 3.13, we measured both at 14.5 s, the
mean of 3 runs after a warm-up, building the commit before the switch. Most
of that time is spent in `mkdocstrings`.

### The built site

We built the commit before the switch with ProperDocs 1.6.7 and with MkDocs
NG 1.12.0, from the same configuration file, and compared the output. Both
have the same 306 pages and the same 4,939 search index entries, and the
pages' content is the same. The differences are those listed in
[What changes in the built site](#what-changes-in-the-built-site).

### On Read the Docs

Before the switch, the Read the Docs [build log][rtd-before] (2026-12-12)
shows the command `uv run --no-sync mkdocs build --config-file .properdocs.yml`
and the warning that `mkdocs-gen-files` and `mkdocs-literate-nav` print
when they run under MkDocs rather than ProperDocs: the published site was
built by MkDocs 1.6.1, which `mkdocstrings`, `mkdocs-gen-files` and
`mkdocs-literate-nav` install. After
the switch, the same command with `mkdocs.yml` runs MkDocs NG, and the
[build log][rtd-after] shows no warning.

## Switching back

To go back, reverse the steps: install `properdocs` and the theme package
your site uses, rename `mkdocs.yml` to `properdocs.yml` or keep it (ProperDocs
reads `mkdocs.yml` too), and run `properdocs` instead of `mkdocs`. Your site
needs no other changes, unless you started using features that ProperDocs
doesn't have, such as the [`llms_txt`](configuration.md#llmstxt) plugin or
[multi-language sites](multi-language-sites.md).

## Sources

*   ProperDocs: [release history](https://pypi.org/project/properdocs/#history),
    [commits](https://github.com/properdocs/properdocs/commits/master/),
    [pull requests](https://github.com/properdocs/properdocs/pulls),
    [release notes](https://properdocs.org/about/release-notes/) and the
    source code of 1.6.7.
*   MkDocs NG: [release history](https://pypi.org/project/mkdocs-ng/#history)
    and [release notes](../about/release-notes.md).
*   holidays: [pull request #4537][holidays-pr] and its commit
    [`00f6e96`](https://github.com/vacanza/holidays/commit/00f6e96b99c09ad4b80f004bce0ccec8442f64b2),
    and the Read the Docs build logs [before][rtd-before] and
    [after][rtd-after] the switch.

[ProperDocs]: https://properdocs.org/
[open an issue]: https://github.com/mkdocs-ng/mkdocs/issues
[text fragment]: https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Fragment/Text_fragments
[#46]: https://github.com/properdocs/properdocs/pull/46
[#59]: https://github.com/properdocs/properdocs/pull/59
[#60]: https://github.com/properdocs/properdocs/pull/60
[#84]: https://github.com/properdocs/properdocs/pull/84
[#86]: https://github.com/properdocs/properdocs/pull/86
[#87]: https://github.com/properdocs/properdocs/pull/87
[holidays]: https://github.com/vacanza/holidays
[holidays-docs]: https://holidays.readthedocs.io/
[holidays-pr]: https://github.com/vacanza/holidays/pull/4537
[rtd-before]: https://app.readthedocs.org/projects/holidays/builds/36602510/
[rtd-after]: https://app.readthedocs.org/projects/holidays/builds/36832123/
