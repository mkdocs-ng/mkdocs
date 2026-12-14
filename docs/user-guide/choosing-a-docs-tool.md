---
description: "Which documentation tool to use for Markdown docs or a Python project in 2026: MkDocs NG, Sphinx, Zensical, Docusaurus, Starlight and VitePress compared, and how to start in five minutes."
---

# Choosing a Documentation Tool

Which tool to pick for Markdown docs or a Python project, and how to start.

---

Short answer: **for a Python project written in Markdown, use MkDocs NG with
mkdocstrings for the API reference.** It installs with `pip`, needs no
Node.js, runs the whole MkDocs plugin ecosystem, and builds 1,000 pages in
seconds. Choose Sphinx if you write reStructuredText or need PDF output
through LaTeX, and Docusaurus, Starlight or VitePress if your project and
team already live in JavaScript.

Facts on this page were checked on 2026-12-14 against each project's
documentation and package registry; see [Sources](#sources). If something
here is wrong or out of date, please [open an issue].

## At a glance

Tool | Built on | Pages in | Python API docs | Plugins | `llms.txt`
--- | --- | --- | --- | --- | ---
MkDocs NG | Python | Markdown | mkdocstrings | All MkDocs plugins | Built in
Sphinx | Python | reST; Markdown via MyST | autodoc | Sphinx extensions | Extension
Zensical | Rust, Python | Markdown | mkdocstrings | 35 MkDocs plugins, rewritten | Built in
Docusaurus | Node.js, React | Markdown, MDX | No | Docusaurus plugins | Plugin
Starlight | Node.js, Astro | Markdown, MDX, Markdoc | No | Starlight plugins | Plugin
VitePress | Node.js, Vue | Markdown | No | Vite plugins | Plugin

Versions checked: MkDocs NG <!-- latest-release -->, Sphinx 9.2.0
(2026-10-21), Zensical 0.1.6 (2026-12-08), Docusaurus 3.10.2, Starlight
0.43.3 and VitePress 1.6.4. Zensical reimplements mkdocstrings and its
other supported plugins instead of running the MkDocs ones.

## Which one should I use?

*   **A Python library, CLI or service, with docs in Markdown:** MkDocs NG.
    One `mkdocs.yml`, a theme such as [Sumi](https://sumi.mkdocs-ng.org/),
    and [mkdocstrings](https://mkdocstrings.github.io/) to turn docstrings
    into an API reference. [Start below](#start-a-python-project).
*   **You already have an MkDocs site:** keep it, and switch the package to
    MkDocs NG so it keeps getting fixes. The `mkdocs` command, `mkdocs.yml`,
    plugins and themes stay as they are; see
    [Is MkDocs Still Maintained?](is-mkdocs-still-maintained.md) and
    [MkDocs Alternatives Compared](../about/comparison.md).
*   **You write reStructuredText, or need PDF and ePub output:** Sphinx. It is
    what CPython and much of the scientific Python stack use, and intersphinx
    links API references across projects.
*   **Your site uses Material for MkDocs and only plugins Zensical supports:**
    Zensical, from the team behind Material for MkDocs, if you're ready to
    move to a new build tool. See
    [Material for MkDocs End of Life](material-end-of-life.md).
*   **A JavaScript project, or docs with interactive React, Vue or Astro
    components:** Docusaurus, VitePress or Starlight. They need Node.js and
    have no built-in way to document Python code from its docstrings.

## Why MkDocs NG for Markdown docs

*   **Plain Markdown and one YAML file.** Pages are `.md` files in a `docs/`
    folder, and the navigation, theme and plugins are set in `mkdocs.yml`.
*   **A large plugin ecosystem.** MkDocs NG runs plugins
    written for MkDocs: API references, versioned docs, blogs, redirects, git
    dates, diagrams and more. The [plugin catalog](https://catalog.mkdocs-ng.org/)
    lists them.
*   **Fast builds.** In [our benchmark](../about/comparison.md#build-speed),
    a 1,000-page site built in 8.8 seconds with MkDocs NG 1.11.0, against
    23.5 s for Sphinx, 32.9 s for Starlight, 85.4 s for VitePress and 106.6 s
    for Docusaurus. MkDocs NG 1.12.0 builds pages in parallel and is faster
    again.
*   **Docs AI agents can read.** The built-in `llms_txt` plugin writes
    `llms.txt` and a Markdown copy of every page, with mkdocstrings API
    pages converted too; see [Docs for AI Agents](docs-for-ai-agents.md).
*   **Python only.** No Node.js toolchain in CI, and the same environment
    builds your package and your docs.
*   **Maintained.** <!-- release-count --> releases since April 2026, and
    MkDocs NG 1.x keeps getting bug, security and compatibility fixes; see
    [Versioning and support](../about/release-notes.md#versioning-and-support).

## Start a Python project

For a package in `src/mypackage/`:

1.  Install MkDocs NG, the Sumi theme and mkdocstrings:

    ```bash
    pip install mkdocs-ng mkdocs-sumi "mkdocstrings[python]"
    ```

2.  Create `mkdocs.yml` next to `pyproject.toml`:

    ```yaml
    site_name: mypackage
    site_url: https://example.github.io/mypackage/

    theme: sumi

    plugins:
      - search
      - sumi
      - llms_txt
      - mkdocstrings:
          handlers:
            python:
              paths: [src]
    ```

3.  Write `docs/index.md`, and `docs/reference.md` with one line that pulls
    in the API reference from your docstrings:

    ```markdown
    # API reference

    ::: mypackage
    ```

4.  Preview the site while you write, then check it:

    ```bash
    mkdocs serve
    mkdocs build --strict
    ```

5.  Publish it, for example to GitHub Pages with `mkdocs gh-deploy`. See
    [Deploying Your Docs](deploying-your-docs.md) for Read the Docs, Netlify
    and others.

[Getting Started](../getting-started.md) walks through a site step by step.

## Sources

*   Package registries: [mkdocs-ng](https://pypi.org/project/mkdocs-ng/),
    [sphinx](https://pypi.org/project/Sphinx/),
    [zensical](https://pypi.org/project/zensical/),
    [@docusaurus/core](https://www.npmjs.com/package/@docusaurus/core),
    [@astrojs/starlight](https://www.npmjs.com/package/@astrojs/starlight),
    [vitepress](https://www.npmjs.com/package/vitepress).
*   Documentation: [Sphinx](https://www.sphinx-doc.org/),
    [MyST-Parser](https://myst-parser.readthedocs.io/),
    [Zensical MkDocs plugin support](https://zensical.org/docs/compatibility/mkdocs/plugins/),
    [Docusaurus](https://docusaurus.io/docs),
    [Starlight](https://starlight.astro.build/),
    [VitePress](https://vitepress.dev/),
    [mkdocstrings](https://mkdocstrings.github.io/).
*   Build times: [MkDocs Alternatives Compared](../about/comparison.md#build-speed),
    measured on 2026-11-04 with the script in
    [`benchmarks/`](https://github.com/mkdocs-ng/mkdocs/tree/main/benchmarks).

[open an issue]: https://github.com/mkdocs-ng/mkdocs/issues
