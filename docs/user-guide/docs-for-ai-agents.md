---
description: "Give coding agents and LLMs your documentation as clean Markdown: per-page Markdown, llms.txt, Python API reference from mkdocstrings, and content negotiation, with one MkDocs NG setting."
---

# Docs for AI Agents

Serve your documentation to coding agents and LLMs as Markdown, not just HTML.

---

Agents read documentation to answer questions and write code against your
project. HTML pages work, but they cost an agent many tokens of navigation,
scripts and markup, and copying them into a chat loses structure. MkDocs NG
publishes a clean Markdown version of every page next to the HTML, an
[llms.txt] index, and, for Python projects, the API reference that
[mkdocstrings] generates.

## Turn it on

Add the built-in `llms_txt` plugin, and keep `search` if you use it:

```yaml
site_url: https://example.com/
site_description: Short summary of the project.

plugins:
  - search
  - llms_txt:
      full_output: true
```

`mkdocs new` turns it on for new sites. There is nothing to install: the
plugin comes with MkDocs NG, and it works with every theme.

## What you get

| Output | Address | What it holds |
| --- | --- | --- |
| A Markdown version of each page | The page's source path, e.g. `user-guide/install.md` | The page's own Markdown, with macros and snippets expanded and relative links still working. |
| `llms.txt` | Site root | The site name and description, then a link to every page's Markdown, grouped by navigation section, each with the page's `description`. |
| `llms-full.txt` | Site root (with `full_output`) | Every page in navigation order, in one file. |
| A Markdown link in every page's `<head>` | `<link rel="alternate" type="text/markdown">` | Tells agents, crawlers and browser tools where the Markdown version is, and where `llms.txt` is. |

Each language of a [multi-language site](multi-language-sites.md) gets its
own `llms.txt` and Markdown pages under its directory.

Give every page a `description` in its [meta-data](writing-your-docs.md#meta-data):
it is the line an agent reads in `llms.txt` to decide which page to open.

## Python API reference

Python documentation usually builds its API reference with mkdocstrings: a
page holds a line such as `::: mypkg.client`, and the build replaces it with
the classes, functions, signatures and docstrings of that module.

The Markdown version keeps the page's own Markdown as you wrote it, and
replaces each `::: identifier` block with the Markdown of what it generated:

````markdown
### `Client`

```python
Client(base_url: str, timeout: float = 10.0)
```

An HTTP client for the service.

**Parameters:**

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `base_url` | `str` | Where the service runs. | *required* |
| `timeout` | `float` | Seconds before a request fails. | `10.0` |
````

So an agent reading `llms-full.txt` gets the whole manual: your guides as
written, and the API reference with every signature and parameter. Source
code listings (`show_source`) are left out.

## How agents find the Markdown

*   **`llms.txt`** at the site root lists every page, for agents and for tools
    that index documentation.
*   **The `<head>` link** on each HTML page points to its Markdown version, so
    an agent that lands on a page can switch to Markdown.
*   **Content negotiation**: a request for a page with an `Accept:
    text/markdown` header gets the Markdown version instead of the HTML.
    Browsers keep getting HTML.

`mkdocs serve` does content negotiation out of the box, so you can try it
locally:

```console
$ curl -H "Accept: text/markdown" http://127.0.0.1:8000/user-guide/
```

On a static host, content negotiation needs a small function on the server.
Read the Docs does it for every site it hosts. For Cloudflare Pages, save the
following as `docs/_worker.js`; the same script also works as a Cloudflare
Worker on a route in front of another host, such as GitHub Pages:

```javascript
// Serve each page's Markdown version to clients that ask for text/markdown,
// such as coding agents. Browsers keep getting HTML.

function prefersMarkdown(accept) {
  const quality = {};
  for (const item of accept.split(',')) {
    const [type, ...params] = item.split(';').map((part) => part.trim().toLowerCase());
    const q = params.find((param) => param.startsWith('q='));
    quality[type] = q ? Number(q.slice(2)) || 0 : 1;
  }
  const markdown = quality['text/markdown'] || 0;
  const html = Math.max(quality['text/html'] || 0, quality['text/*'] || 0, quality['*/*'] || 0);
  return markdown > 0 && markdown >= html;
}

function markdownLink(html) {
  const head = html.slice(0, html.indexOf('</head>'));
  for (const tag of head.match(/<link\b[^>]*>/gi) || []) {
    const href = tag.match(/href=["']([^"']+)["']/i);
    if (/alternate/i.test(tag) && /text\/markdown/i.test(tag) && href) {
      return href[1].replace(/&amp;/g, '&');
    }
  }
  return null;
}

export default {
  async fetch(request, env) {
    const fetchAsset = (req) => (env && env.ASSETS ? env.ASSETS.fetch(req) : fetch(req));
    const response = await fetchAsset(request);
    const type = response.headers.get('Content-Type') || '';
    if (!response.ok || !type.startsWith('text/html')) {
      return response;
    }
    const headers = new Headers(response.headers);
    headers.append('Vary', 'Accept');
    if (!prefersMarkdown(request.headers.get('Accept') || '')) {
      return new Response(response.body, { status: response.status, headers });
    }
    const html = await response.text();
    const href = markdownLink(html);
    if (href) {
      const url = new URL(href, request.url);
      if (url.origin === new URL(request.url).origin) {
        const markdown = await fetchAsset(new Request(url, { headers: request.headers }));
        if (markdown.ok) {
          return new Response(markdown.body, {
            headers: { 'Content-Type': 'text/markdown; charset=utf-8', Vary: 'Accept' },
          });
        }
      }
    }
    return new Response(html, { status: response.status, headers });
  },
};
```

Any other server or edge function can do the same: when the `Accept` header
prefers `text/markdown`, read the page's `<link rel="alternate"
type="text/markdown">` and return that file, with `Vary: Accept` so that
caches keep the two versions apart.

## Copy as Markdown

Readers paste documentation into a chat with an AI assistant, too. A
"Copy as Markdown" link copies the page's Markdown version in one click:

*   The [Sumi] theme has **Copy as Markdown** and **View as Markdown** on every
    page, and can add **Open in Claude** and **Open in ChatGPT**.
*   The built-in `mkdocs` and `readthedocs` themes show it with the
    [`copy_markdown`](choosing-your-theme.md) theme option:

    ```yaml
    theme:
      name: readthedocs
      copy_markdown: true
    ```

## Other tools

The [mkdocs-llmstxt] plugin also works with MkDocs NG. It converts the
rendered HTML of the pages you list under its `sections` option back to
Markdown. Use one of the two, not both: each writes its own `llms.txt`.

[llms.txt]: https://llmstxt.org/
[mkdocstrings]: https://mkdocstrings.github.io/
[mkdocs-llmstxt]: https://github.com/pawamoy/mkdocs-llmstxt
[Sumi]: https://sumi.mkdocs-ng.org/
