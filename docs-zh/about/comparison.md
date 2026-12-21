---
description: "MkDocs 替代方案对比：MkDocs NG、ProperDocs、Zensical、MkDocs 1.6 和 MkDocs 2.0，哪些能运行你的插件和主题，构建有多快，该用哪一个。"
---

# MkDocs 替代方案对比 {#mkdocs-alternatives-compared}

MkDocs NG、ProperDocs、Zensical 和上游 MkDocs 的并排比较。

---

上游 MkDocs 1.x 停止开发之后（见 [MkDocs 还在维护吗？](../user-guide/is-mkdocs-still-maintained.md)），有几个项目为现有的 MkDocs 站点提供了出路。本页从已有站点最关心的角度比较它们：站点能否原样继续构建，插件能否继续运行。

本页内容于 2026-11-01 核对，版本号于 2026-12-14 核对，依据是各项目的 PyPI 发布历史、文档和源代码，见[来源](#sources)。构建时间测于 2026-11-04。各项目变化很快，请以它们的文档为准。如有错误或过时之处，欢迎[提交 issue](https://github.com/mkdocs-ng/mkdocs/issues)。

## 一览 {#at-a-glance}

&nbsp; | MkDocs NG | MkDocs 1.6 | MkDocs 2.0 预发布版 | ProperDocs | Zensical
--- | --- | --- | --- | --- | ---
是什么 | 持续维护的 MkDocs 1.x 分支 | 上游最后一个 1.x 版本 | 上游的重写 | MkDocs 1.6 的分支 | Material for MkDocs 团队开发的新生成器
最新版本 | <!-- latest-release --> | 1.6.1 (2024-08-30) | 2.0.dev6 (2026-09-15) | 1.6.7 (2026-03-20) | 0.1.6 (2026-12-08)
PyPI 包 | `mkdocs-ng` | `mkdocs` | `mkdocs`（`--pre`） | `properdocs` | `zensical`
命令 | `mkdocs` | `mkdocs` | `mkdocs` | `properdocs` | `zensical`
配置 | `mkdocs.yml` | `mkdocs.yml` | 无；存在 `mkdocs.yml` 时拒绝运行 | `properdocs.yml`，找不到时读 `mkdocs.yml` | `mkdocs.yml` 或 `zensical.toml`
运行 MkDocs 插件 | 能 | 能 | 不能 | 能 | 不能；重新实现了 35 个常用插件
运行 MkDocs 主题 | 能 | 能 | 不能 | 能 | 不能；自带主题支持 Material for MkDocs 的配置
Python | 3.10+ | 3.8+ | 3.10+ | 3.9+ | 3.11+
用 Material for MkDocs 构建 1,000 页的站点 | 11.1 秒 | 34.2 秒 | 无法构建 | 32.1 秒 | 15.9 秒；使用缓存时 5.7 秒

测量方法见[构建速度](#build-speed)。

## 我该用哪一个？ {#which-one-should-i-use}

*   **已有 MkDocs 站点，希望它连同插件原样继续构建：** MkDocs NG 或 ProperDocs。两者都能运行 MkDocs 插件和主题。用 MkDocs NG 只需改包名：`mkdocs` 命令、
    `mkdocs.yml`、CI 脚本和 `.readthedocs.yaml` 都不变。ProperDocs 使用自己的
    `properdocs` 命令。
*   **站点用的是 Material for MkDocs，希望在它 2027-05-05 停止维护后原样继续构建：**
    MkDocs NG 加 [MkDocs NG Material](../user-guide/material-end-of-life.md)，它保留
    `material` 主题，并在那之后继续获得安全和兼容性修复。
*   **站点用的是 Material for MkDocs，而且只用 Zensical 重新实现了的插件：** 如果你准备换一个新的生成器，Zensical 是一个选择。请先查看它的插件支持情况，因为其他插件会被忽略。
*   **开始写新的文档，想用 MkDocs 插件生态：** MkDocs NG。`mkdocs new` 会生成一个起步站点。要和 Sphinx、Docusaurus 等工具比较，见[如何选择文档工具](../user-guide/choosing-a-docs-tool.md)。
*   **留在 MkDocs 1.6.1** 目前还能用，但 bug 不再修复，而且它声明支持的 Python
    只到 3.8 至 3.12。
*   **MkDocs 2.0 预发布版**无法构建现有站点。不要用 `pip install --pre` 或
    `uv --prerelease allow` 安装。

## MkDocs 1.6 {#mkdocs-16}

上游 MkDocs 1.x 的最后一个版本是 2024 年 8 月的 1.6.1。为它编写的站点和插件还能用，但此后报告的 bug 一直没有修复，而且它声明支持的 Python 只到 3.8 至 3.12。插件和主题仍会把它作为依赖安装，所以 MkDocs NG 是和它并存并优先生效，而不是替换它。见 [Plugins, themes and the `mkdocs` package](https://mkdocs-ng.org/user-guide/installation/#plugins-themes-and-the-mkdocs-package)（英文）。

## MkDocs 2.0 预发布版 {#mkdocs-20-pre-releases}

上游 MkDocs 2.0 是一次重写，以 `mkdocs` 包的预发布版本发布，所以
`pip install mkdocs` 仍然安装 1.6.1，只有 `pip install --pre mkdocs` 才会安装 2.0。截至 2.0.dev6，它用一个 Jinja 模板（`templates/base.html`）构建一个 Markdown 文件目录。它没有配置文件、插件和主题，发现 `mkdocs.yml` 就报错退出。现有站点无法用它构建。

## ProperDocs {#properdocs}

ProperDocs 是 MkDocs 1.6 的分支，有自己的包名、命令和配置文件名。它能加载为
MkDocs 编写的插件和主题，所以现有站点改用 `properdocs` 命令就能迁过去；它也会读取 `mkdocs.yml`。包括 `mkdocs-redirects`、`mkdocs-gen-files`、`mkdocs-literate-nav`、
`mkdocs-section-index` 和 `mkdocs-rss-plugin` 在内的几个插件现在依赖 ProperDocs，用 `mkdocs` 命令运行时会打印一条建议改用它的警告。这些插件在 MkDocs NG 上照常工作，MkDocs NG 会关掉这条警告。

把 ProperDocs 站点迁到 MkDocs NG 的步骤见[从 ProperDocs 迁移](../user-guide/migrating-from-properdocs.md)。

## Zensical {#zensical}

Zensical 是 Material for MkDocs 背后的团队开发的新静态站点生成器；Material for
MkDocs 已进入维护模式，关键修复持续到 2027-05-05。Zensical 读取现有的 `mkdocs.yml`，支持 Material for MkDocs 的配置。它不运行 MkDocs 插件：它原生重新实现了 35 个常用插件，其余插件的配置会被忽略。`gh-deploy`、`get-deps` 和 `hooks` 不受支持，模板使用 MiniJinja 而不是 Jinja。如果你的站点用 Material for MkDocs，并且只用它支持的插件，它很合适。

## MkDocs NG {#mkdocs-ng}

MkDocs NG 延续 MkDocs 1.x：同样的命令、同样的 `mkdocs.yml`、同样的插件和主题 API，所以切换只是换一个包。在此基础上，它支持新版 Python（3.10 至 3.15），修复了[上游长期未修的 bug](https://mkdocs-ng.org/about/fixed-upstream-issues/)（英文），并加入了新功能，比如为大模型和编程 agent 输出的 `llms.txt`、稳定的 Python API，以及不从
CDN 加载任何资源的内置主题。每次改动都会用约 30 个常用插件、主题和 Markdown
扩展实际构建站点来测试。见 [Switching to MkDocs NG](https://mkdocs-ng.org/user-guide/migrating/)（英文）。

## 构建速度 {#build-speed}

我们用每个工具构建同一个生成的站点：Markdown 页面包含标题、列表、表格、代码块和页面间链接，每 49 页一个分区。每个工具都构建所有页面和搜索索引，并在支持的情况下使用相同的 Markdown 扩展。Python 工具取 5 次全新构建的中位数，其他工具取
3 次，逐个依次运行，机器为 4 核 Linux、16 GB 内存、Python 3.13 和 Node.js 22，测于 2026-11-04。脚本是[`benchmarks/compare.py`](https://github.com/mkdocs-ng/mkdocs/tree/main/benchmarks)，你可以在自己的机器上复现。

### 全新构建 1,000 页 {#clean-build-of-1000-pages}

工具 | 主题 | 时间
--- | --- | ---
MkDocs NG 1.11.0 | `mkdocs` | 8.8 秒
MkDocs NG 1.11.0 | Material for MkDocs（`mkdocs-ng-material` 9.8.0） | 11.1 秒
MkDocs NG 1.11.0 | [Sumi](https://sumi.mkdocs-ng.org/zh/) 0.2.0 | 12.2 秒
Zensical 0.0.74 | 自带主题，基于 Material for MkDocs | 15.9 秒；使用缓存时 5.7 秒
MkDocs 1.6.1 | `mkdocs` | 16.4 秒
ProperDocs 1.6.7 | `mkdocs` | 16.9 秒
Sphinx 9.2，4 个进程 | Alabaster | 23.5 秒
ProperDocs 1.6.7 | Material for MkDocs 9.8.0 | 32.1 秒
Astro Starlight 0.42.8 | 自带主题 | 32.9 秒；使用缓存时 21.8 秒
MkDocs 1.6.1 | Material for MkDocs 9.8.0 | 34.2 秒
VitePress 1.6.4 | 自带主题 | 85.4 秒
Docusaurus 3.10.2 | 自带主题 | 106.6 秒；使用缓存时 39.3 秒

每个工具都使用默认设置。Zensical、Starlight 和 Docusaurus 会在构建之间保留缓存（分别在 `.cache`、`node_modules/.astro` 和 `node_modules/.cache`）；第一个时间是构建前删除缓存，第二个是保留缓存、在一次无改动构建之后测得。MkDocs NG 在构建之间没有缓存。请同类相比：Zensical 的主题基于 Material for MkDocs，所以最接近的 MkDocs NG
时间是使用 Material 的那一行。ProperDocs 是 MkDocs 1.6 的分支，构建速度和它一样：两者的差别在多次运行的波动范围之内。

### 全新构建 5,000 页 {#clean-build-of-5000-pages}

每个工具运行一次，测于 2026-11-02（ProperDocs 测于 2026-11-04）。

工具 | 主题 | 时间
--- | --- | ---
Zensical 0.0.74，保留缓存 | 自带主题 | 59.2 秒
MkDocs NG 1.11.0rc1 | `mkdocs` | 59.6 秒
MkDocs NG 1.11.0rc1 | Sumi 0.2.0 | 67.6 秒
MkDocs NG 1.11.0rc1 | Material for MkDocs（`mkdocs-ng-material` 9.8.0） | 134.5 秒
Zensical 0.0.74，清除缓存 | 自带主题 | 185.7 秒
MkDocs 1.6.1 | `mkdocs` | 340.0 秒
ProperDocs 1.6.7 | `mkdocs` | 341.2 秒

使用 Material for MkDocs 时，每个页面都包含完整的导航，所以这个站点的 HTML 超过
4 GB，这占了大部分时间。Zensical 为它生成的缓存另占 8 GB。

### `serve` 中显示一次编辑 {#showing-an-edit-in-serve}

在 1,000 页的站点里保存一个页面后，开发服务器多久能提供改动后的页面，取 5 次编辑的中位数，测于 2026-11-04：

工具 | 主题 | 时间
--- | --- | ---
Zensical 0.0.74 | 自带主题，基于 Material for MkDocs | 1.2 秒
MkDocs NG 1.11.0 | `mkdocs` | 1.2 秒
MkDocs NG 1.11.0 | Sumi 0.2.0 | 1.8 秒
MkDocs NG 1.11.0 | Material for MkDocs（`mkdocs-ng-material` 9.8.0） | 2.7 秒
ProperDocs 1.6.7 | `mkdocs` | 17.9 秒
MkDocs 1.6.1 | `mkdocs` | 18.6 秒
MkDocs 1.6.1 | Material for MkDocs 9.8.0 | 35.9 秒
ProperDocs 1.6.7 | Material for MkDocs 9.8.0 | 37.3 秒

Zensical 只重新构建改动过的页面。MkDocs NG 会为整个站点运行插件事件，因为一个页面变化时，插件可能改动任何页面，但它会复用未改动页面已渲染好的 Markdown 和
HTML。MkDocs 1.6.1 和 ProperDocs 会重新构建整个站点。

## 来源 {#sources}

*   PyPI 发布历史：
    [mkdocs-ng](https://pypi.org/project/mkdocs-ng/#history)、
    [mkdocs](https://pypi.org/project/mkdocs/#history)、
    [properdocs](https://pypi.org/project/properdocs/#history)、
    [zensical](https://pypi.org/project/zensical/#history)。
*   MkDocs 2.0：[包说明](https://pypi.org/project/mkdocs/2.0.dev6/)以及 2.0.dev6 的源代码。
*   ProperDocs：[文档](https://properdocs.org/)以及 1.6.7 的源代码。
*   Zensical：
    [从 MkDocs 迁移](https://zensical.org/docs/compatibility/mkdocs/migration/)、
    [MkDocs 插件支持](https://zensical.org/docs/compatibility/mkdocs/plugins/)。
*   Material for MkDocs 的维护状态：
    [upcoming changes](https://zensical.org/upcoming-changes/#material-for-mkdocs)。
