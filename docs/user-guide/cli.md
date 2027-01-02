---
description: "Every mkdocs command and option: new, serve, build, gh-deploy and get-deps."
---

# Command Line Interface

::: mkdocs-click
    :module: mkdocs.__main__
    :command: cli
    :prog_name: mkdocs
    :style: table
    :list_subcommands: true

## Build cache

Since version 1.14, `mkdocs build`, `mkdocs serve` and `mkdocs gh-deploy` keep the converted
Markdown of each page in `.cache/mkdocs`, next to the config file. The next
build only converts the pages that changed since, so building again and
starting `mkdocs serve` take less time. The built site, and the warnings of
the build, are the same with and without it.

The cache is used for sites of 64 pages or more, and only when every Markdown
extension is known to give the same HTML for the same Markdown, which is the
condition of the parallel build too (see
[Page events](../dev-guide/plugins.md#page-events)). A page is converted again
when its Markdown changes, including what plugins do to it, when a file it
links to is added or removed, and when the version of MkDocs, the installed
packages, the Markdown extensions or their options change.

The directory ignores itself in Git, and it is safe to delete at any time.
Conversions that no build has used for 30 days are removed. On CI, a build
only gains from it when `.cache/mkdocs` is kept from one run to the next.

`--no-cache` turns it off for one command:

```bash
mkdocs build --no-cache
```
