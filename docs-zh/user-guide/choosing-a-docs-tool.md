---
description: "2026 年用什么写文档：Markdown 文档或 Python 项目该选哪个文档工具。MkDocs NG、Sphinx、Zensical、Docusaurus、Starlight 和 VitePress 对比，以及五分钟上手。"
---

# 如何选择文档工具 {#choosing-a-documentation-tool}

为 Markdown 文档或 Python 项目挑选工具，以及怎么开始。

---

简短回答：**用 Markdown 写的 Python 项目，选 MkDocs NG，再用 mkdocstrings 生成
API 参考。** 它用 `pip` 安装，不需要 Node.js，能运行整个 MkDocs 插件生态，构建
1,000 页只要几秒。如果你写 reStructuredText，或需要通过 LaTeX 输出 PDF，选 Sphinx；如果你的项目和团队本来就在 JavaScript 生态里，选 Docusaurus、Starlight 或 VitePress。

本页内容于 2026-12-14 对照各项目的文档和包仓库核对，见[来源](#sources)。如有错误或过时之处，欢迎[提交 issue][open an issue]。

## 一览 {#at-a-glance}

工具 | 基于 | 页面格式 | Python API 文档 | 插件 | `llms.txt`
--- | --- | --- | --- | --- | ---
MkDocs NG | Python | Markdown | mkdocstrings | 所有 MkDocs 插件 | 内置
Sphinx | Python | reST；经 MyST 支持 Markdown | autodoc | Sphinx 扩展 | 扩展
Zensical | Rust、Python | Markdown | mkdocstrings | 35 个 MkDocs 插件（重写） | 内置
Docusaurus | Node.js、React | Markdown 和 MDX | 无 | Docusaurus 插件 | 插件
Starlight | Node.js、Astro | Markdown、MDX 和 Markdoc | 无 | Starlight 插件 | 插件
VitePress | Node.js、Vue | Markdown | 无 | Vite 插件 | 插件

核对的版本：MkDocs NG <!-- latest-release -->、Sphinx 9.2.0 (2026-10-21)、Zensical 0.1.6 (2026-12-08)、Docusaurus 3.10.2、Starlight 0.43.3 和 VitePress 1.6.4。Zensical 重新实现了 mkdocstrings 和它支持的其他插件，而不是运行 MkDocs 版本的插件。

## 我该用哪一个？ {#which-one-should-i-use}

*   **用 Markdown 写文档的 Python 库、命令行工具或服务：** MkDocs NG。一个
    `mkdocs.yml`，一个主题（比如 [Sumi](https://sumi.mkdocs-ng.org/zh/)），再用
    [mkdocstrings](https://mkdocstrings.github.io/) 把 docstring 变成 API 参考。
    [从下面开始](#start-a-python-project)。
*   **已经有 MkDocs 站点：** 保留它，把包换成 MkDocs NG，让它继续得到修复。
    `mkdocs` 命令、`mkdocs.yml`、插件和主题都不变；见
    [MkDocs 还在维护吗？](is-mkdocs-still-maintained.md)和
    [MkDocs 替代方案对比](../about/comparison.md)。
*   **写 reStructuredText，或需要输出 PDF 和 ePub：** Sphinx。CPython 和大部分科学计算 Python 项目都在用它，intersphinx 可以在项目之间互相链接 API 参考。
*   **站点用的是 Material for MkDocs，并且只用 Zensical 支持的插件：** 如果你准备换一个新的构建工具，可以选 Material for MkDocs 团队开发的 Zensical。见
    [Material for MkDocs 停止维护](material-end-of-life.md)。
*   **JavaScript 项目，或文档里需要可交互的 React、Vue、Astro 组件：** Docusaurus、
    VitePress 或 Starlight。它们需要 Node.js，也没有内置从 docstring 生成 Python
    代码文档的方式。

## 为什么用 MkDocs NG 写 Markdown 文档 {#why-mkdocs-ng-for-markdown-docs}

*   **纯 Markdown 加一个 YAML 文件。** 页面是 `docs/` 目录下的 `.md` 文件，导航、主题和插件都在 `mkdocs.yml` 里设置。
*   **插件生态庞大。** MkDocs NG 能运行为 MkDocs 编写的插件：API 参考、多版本文档、博客、重定向、git 日期、图表等等。[插件目录](https://catalog.mkdocs-ng.org/)里都能找到。
*   **构建快。** 在[我们的基准测试](../about/comparison.md#build-speed)里，一个 1,000 页的站点用 MkDocs NG 1.11.0 构建只要 8.8 秒，Sphinx 是 23.5 秒，Starlight 32.9 秒，
    VitePress 85.4 秒，Docusaurus 106.6 秒。MkDocs NG 1.12.0 并行构建页面，速度更快。
*   **AI agent 也能读。** 内置的 `llms_txt` 插件会生成 `llms.txt` 和每个页面的
    Markdown 副本，mkdocstrings 生成的 API 页面也会一并转换；见
    [Docs for AI Agents](https://mkdocs-ng.org/user-guide/docs-for-ai-agents/)（英文）。
*   **只用 Python。** CI 里不需要 Node.js 工具链，构建包和构建文档用同一个环境。
*   **持续维护。** 自 2026 年 4 月以来发布了 <!-- release-count --> 个版本，MkDocs NG 1.x
    会持续得到 bug、安全和兼容性修复；见
    [Versioning and support](https://mkdocs-ng.org/about/release-notes/#versioning-and-support)（英文）。

## 为 Python 项目搭建文档 {#start-a-python-project}

假设包在 `src/mypackage/` 下：

1.  安装 MkDocs NG、Sumi 主题和 mkdocstrings：

    ```bash
    pip install mkdocs-ng mkdocs-sumi "mkdocstrings[python]"
    ```

2.  在 `pyproject.toml` 旁边创建 `mkdocs.yml`：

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

3.  编写 `docs/index.md`，再写一个 `docs/reference.md`，用一行从 docstring 拉取
    API 参考：

    ```markdown
    # API 参考

    ::: mypackage
    ```

4.  边写边预览，写完检查一遍：

    ```bash
    mkdocs serve
    mkdocs build --strict
    ```

5.  发布，比如用 `mkdocs gh-deploy` 发布到 GitHub Pages。Read the Docs、Netlify
    等平台见 [Deploying Your Docs](https://mkdocs-ng.org/user-guide/deploying-your-docs/)（英文）。

[Getting Started](https://mkdocs-ng.org/getting-started/)（英文）会一步步带你搭一个站点。

## 来源 {#sources}

*   包仓库：[mkdocs-ng](https://pypi.org/project/mkdocs-ng/)、
    [sphinx](https://pypi.org/project/Sphinx/)、
    [zensical](https://pypi.org/project/zensical/)、
    [@docusaurus/core](https://www.npmjs.com/package/@docusaurus/core)、
    [@astrojs/starlight](https://www.npmjs.com/package/@astrojs/starlight)、
    [vitepress](https://www.npmjs.com/package/vitepress)。
*   文档：[Sphinx](https://www.sphinx-doc.org/)、
    [MyST-Parser](https://myst-parser.readthedocs.io/)、
    [Zensical MkDocs 插件支持](https://zensical.org/docs/compatibility/mkdocs/plugins/)、
    [Docusaurus](https://docusaurus.io/docs)、
    [Starlight](https://starlight.astro.build/)、
    [VitePress](https://vitepress.dev/)、
    [mkdocstrings](https://mkdocstrings.github.io/)。
*   构建时间：[MkDocs 替代方案对比](../about/comparison.md#build-speed)，测于 2026-11-04，脚本在 [`benchmarks/`](https://github.com/mkdocs-ng/mkdocs/tree/main/benchmarks)。

[open an issue]: https://github.com/mkdocs-ng/mkdocs/issues
