---
name: generate-release-note
description: Generate and insert a user-facing release note entry for the current GitHub pull request in docs/about/release-notes.md. Use when the user asks to create a release note, changelog entry, user-facing PR summary, or to update release notes for a PR.
---

# Generate Release Note

## Overview

Generate one concise, user-facing release note entry for the current PR and insert it into the latest release section of `docs/about/release-notes.md`.

## Workflow

1. Inspect the current release note style:

   ```bash
   sed -n '1,120p' docs/about/release-notes.md
   ```

2. Gather current PR context:

   ```bash
   gh pr view --json number,title,body,url,closingIssuesReferences,files,commits
   ```

3. Draft one release note bullet in the style of the latest section. Use English by default.

4. Choose the target category:
   - `Fixed` for bug fixes and corrected user-visible behavior.
   - `Added` for new user-facing capabilities.
   - `Changed` for changed behavior, defaults, or compatibility.
   - `Maintenance` for dependencies, packaging, CI, release automation, or maintainer-facing work.
   - Prefer an existing category in the latest release section when it fits.

5. Insert the bullet:

   ```bash
   python3 .agents/skills/generate-release-note/scripts/insert_release_note.py \
     --category Fixed \
     --note '* Fix anchor link validation so strict builds fail when missing anchors are reported as warnings. #30'
   ```

6. Re-read the top of `docs/about/release-notes.md` and make sure the entry landed in the correct latest release section.

## Placement Rules

Always update `docs/about/release-notes.md`. Insert into the first `## Version ... (...)` section in the file, which is the current next-release section.

If the top section is an unreleased version such as `## Version 1.7.1 (Unreleased)`, use that section. If the next version number is already known, use that version section. Do not insert into older published versions.

When a target category already exists, append the entry at the end of that category. When it does not exist, create the category inside the latest release section before the next version heading.

## Entry Style

Match the existing release note source style:

- Use `* ` bullets.
- Write concise, user-facing English: one or two sentences per entry, saying what changed and why it matters. Leave details, background and long benchmarks to the linked docs page or PR.
- Keep the version intro to one or two sentences. Use a `### Highlights` list (bold lead plus one sentence) only for the few changes most users care about.
- Describe behavior or value users can observe.
- Avoid implementation details such as file names, commit hashes, tests, or internal refactors unless directly relevant to users.
- Use backticks for commands, options, configuration keys, package names, and code-like terms.

Examples:

```markdown
* Fix `mkdocs serve --livereload` so the option is recognized correctly again. #4
* Remove the unmaintained `mergedeep` dependency by replacing it with an internal deep-merge helper for inherited YAML configuration. #29
```

## Link Rules

If `closingIssuesReferences` has user issues, end the entry with the issue number references such as `#30`. Keep issue references short in the source file; `docs/hooks.py` rewrites them to the correct GitHub issue links during docs rendering.

If there is no user issue, end the entry with the bare PR number reference such as `#123`.

If multiple user issues are relevant, include all issue references at the end of the same bullet.

If the change fixes something reported to upstream MkDocs (`mkdocs/mkdocs`), add the upstream issue, pull request or discussion after this repository's reference as a full Markdown link, so readers can tell it was a long-standing upstream problem:

```markdown
* Built-in search splits search terms with the plugin's `separator` too. #235, upstream [#3410](https://github.com/mkdocs/mkdocs/issues/3410)
```

`docs/hooks.py` leaves such links pointing upstream. Also add a row for it to `docs/about/fixed-upstream-issues.md`. These links belong in the docs only: keep upstream references out of commit messages and pull request text, as `AGENTS.md` says.

## Verification

After insertion, check:

- The entry is under the latest `## Version ... (...)` section.
- The category heading is appropriate and matches nearby release note style.
- Issue-backed entries use bare issue references.
- PR-backed entries use bare PR references.
- The entry is not duplicated.
