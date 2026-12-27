---
description: "把 ProperDocs 站点迁到 MkDocs NG：换掉包，把 properdocs.yml 改名为 mkdocs.yml，改用 mkdocs 命令。以 holidays 库的文档为例。"
---

# 从 ProperDocs 迁移 {#migrating-from-properdocs}

把 ProperDocs 站点迁到 MkDocs NG，以 `holidays` 库的文档为例。

---

[ProperDocs] 和 MkDocs NG 都是 MkDocs 1.6.1 的分支。ProperDocs 把包名、命令、配置文件和主题包都改名为 `properdocs`；MkDocs NG 保留了原来的名字：`mkdocs` 命令、`mkdocs.yml`、`import mkdocs` 和内置主题。所以从 ProperDocs 迁到 MkDocs NG，主要就是把这些改名改回来。Markdown、导航和插件都不用动。

`holidays` 库的文档在 2026 年 12 月通过 [pull request #4537][holidays-pr] 从 ProperDocs 迁到了 MkDocs NG。它给出的理由是：ProperDocs 自 2026 年 3 月的 1.6.7 以来没有新版本，而 MkDocs NG 仍在维护；MkDocs NG 恢复了标准的 `mkdocs` 命令和 `mkdocs.yml`，并内置 `readthedocs` 主题。他们自己在 WSL 上的测速是 MkDocs NG 9.7 秒、ProperDocs 10.7 秒。详情见[案例](#example-the-holidays-library)。

本页内容于 2026-12-21 核对。如有错误或过时之处，欢迎[提交 issue][open an issue]。

## 对比 {#side-by-side}

&nbsp; | ProperDocs | MkDocs NG
--- | --- | ---
PyPI 包名 | `properdocs` | `mkdocs-ng`
命令 | `properdocs` | `mkdocs`
配置文件 | `properdocs.yml`，找不到时读 `mkdocs.yml` | `mkdocs.yml`
`mkdocs` 和 `readthedocs` 主题 | 单独的包：`properdocs-theme-mkdocs`、`properdocs-theme-readthedocs` | 内置
插件 | 读取 `mkdocs.plugins` 和 `properdocs.plugins` 两种 entry point | 读取 `mkdocs.plugins` entry point
Python | 3.9 及以上 | 3.10 至 3.15
发布 | 3 个（1.6.5 至 1.6.7），都在 2026 年 3 月 | 自 2026 年 4 月以来 <!-- release-count --> 个，最新为 <!-- latest-release -->

ProperDocs 的最新版本是 2026-03-20 的 1.6.7。它主分支上最近的一次提交是 2026-10-23。最近的三个 pull request（[#84]、[#86]、[#87]）在 2026-10-22 到 2026-11-28 之间提交，都还没有合并。其中一些未合并的 pull request，在 MkDocs NG 里有对应的改动：

ProperDocs 的 pull request | MkDocs NG
--- | ---
[#46] 校验锚点链接时去掉 `#:~:text=` | 1.11.0：带 [text fragment] 的链接不再报告为锚点缺失
[#59] 提供 `page.content_title` 属性 | 1.8.0：`page.content_title`
[#60] 允许文档放在项目根目录 | 1.11.0：[`docs_dir: .`](https://mkdocs-ng.org/user-guide/configuration/#docs_dir)（英文）
[#86] 为 Read the Docs 写自定义构建步骤 | 不需要：Read the Docs 内置的 MkDocs 构建会运行 MkDocs NG，见[下文](#read-the-docs)
[#87] 允许表格不用 Bootstrap 样式 | 1.12.1：`no-bootstrap-table` class

## 切换 {#switch}

1.  **换包。** 在依赖列表里，把 `properdocs`、`properdocs-theme-mkdocs` 和 `properdocs-theme-readthedocs` 换成 `mkdocs-ng`：

    ```diff
    -properdocs>=1.6.6,<2
    -properdocs-theme-readthedocs>=1.6.5,<2
    +mkdocs-ng>=1.12,<2
    ```

    `mkdocs-gen-files`、`mkdocs-literate-nav`、`mkdocs-redirects` 等插件同时依赖 `properdocs` 和 `mkdocs`，所以这两个包可能还会留在环境里。这没有关系：`mkdocs` 命令运行的是 MkDocs NG，[mike](https://mkdocs-ng.org/user-guide/versioned-docs/)（英文）也会用 MkDocs NG 构建。检查一下：

    ```console
    $ mkdocs --version
    mkdocs, version 1.12.0 from /path/to/site-packages/mkdocs_ng/mkdocs (Python 3.13)
    ```

2.  **把配置文件** `properdocs.yml` **改名为** `mkdocs.yml`。如果想保留原来的名字，用 `-f` 指定，例如 `mkdocs build -f properdocs.yml`，MkDocs NG 照样能读。

3.  **把脚本、Makefile、CI 工作流和 `.readthedocs.yaml` 里的 `properdocs` 命令换成 `mkdocs`**：

    ```diff
    -properdocs build -f .properdocs.yml
    +mkdocs build
    ```

4.  **改掉你自己代码里的 `properdocs` 名字**（如果有的话）：

    *   hooks 和本地插件：`from properdocs...` 改成 `from mkdocs...`。从 PyPI 安装的插件不用改：支持 ProperDocs 的插件同时注册在 `mkdocs.plugins` 下，MkDocs NG 读的就是它。
    *   主题覆盖（`custom_dir`）：模板变量 `properdocs_version` 改成 `mkdocs_version`。
    *   针对内置主题写的 CSS 或 JavaScript：元素 id 和变量名与 MkDocs 1.6.1 相同，例如 `mkdocs-search-query`、`mkdocs_search_modal` 和 `mkdocs_page_name`，而不是 `properdocs-search-query`、`properdocs_search_modal` 和 `properdocs_page_name`。

5.  **用 `--strict` 构建**，有变化的地方都会作为错误显示出来：

    ```bash
    mkdocs build --strict
    ```

想在改动任何东西之前先试一下 MkDocs NG，可以用 uv 在临时环境里跑一次，做法见 [Switching to MkDocs NG](https://mkdocs-ng.org/user-guide/migrating/#try-it-first)（英文）；如果配置文件叫 `properdocs.yml`，加上 `-f properdocs.yml`。

### 构建出的站点有什么不同 {#what-changes-in-the-built-site}

页面用同样的 Markdown 和同样的插件构建，内容相同。下面这些差别来自 MkDocs NG 本身：

*   内置主题从你的站点加载 highlight.js，而不是从 CDN。
*   指向其他网站的链接会带上 [`rel="external"`](https://mkdocs-ng.org/user-guide/writing-your-docs/#external-links)（英文）。
*   `readthedocs` 主题的页脚写的是 “Built with MkDocs”，链接到 MkDocs NG。
*   内置主题的元素 id 和 JavaScript 变量以 `mkdocs` 开头，见第 4 步。

与 MkDocs 1.6.1 的其他差别，例如最低要求 Python 3.10，见 [Switching to MkDocs NG](https://mkdocs-ng.org/user-guide/migrating/#what-changes)（英文）。

## Read the Docs {#read-the-docs}

Read the Docs 内置的 MkDocs 构建（`.readthedocs.yaml` 里的 `mkdocs:`）运行的是 `mkdocs` 命令。把 `configuration` 改成改名后的文件：

```diff
 mkdocs:
-  configuration: .properdocs.yml
+  configuration: mkdocs.yml
```

装了 MkDocs NG，这个命令就是 MkDocs NG。用 ProperDocs 时，它并不是 ProperDocs，因为 `properdocs` 包没有 `mkdocs` 命令：如果 Read the Docs 或某个插件装了 MkDocs 1.6.1，构建用的就是 MkDocs 1.6.1。下面 [holidays 的构建日志](#on-read-the-docs)就是这种情况。

## 案例：holidays 库 {#example-the-holidays-library}

[holidays] 是一个提供各国家和市场节假日的 Python 库。它的[文档][holidays-docs]大约 300 页，使用 `readthedocs` 主题、`mkdocstrings`、`mkdocs-gen-files`、`mkdocs-literate-nav` 和 `markdown-include`，托管在 Read the Docs 上。它在 2026-12-13 合并的 [pull request #4537][holidays-pr] 里从 ProperDocs 迁到了 MkDocs NG。

### 这个 pull request 改了什么 {#what-the-pull-request-changed}

8 个文件，新增 44 行、删除 44 行，其中 51 行在 `uv.lock` 里：

文件 | 改动
--- | ---
`pyproject.toml` | `properdocs` 和 `properdocs-theme-readthedocs` 换成 `mkdocs-ng>=1.12,<2`
`.properdocs.yml` | 改名为 `mkdocs.yml`
`Makefile`、`make.cmd` | `properdocs build -f .properdocs.yml` 改成 `mkdocs build`，`serve` 同理
`.readthedocs.yaml` | `configuration: .properdocs.yml` 改成 `mkdocs.yml`
`CONTRIBUTING.md`、一个文档脚本 | 名字 ProperDocs 改成 MkDocs NG
`uv.lock` | 加入 `mkdocs-ng`；去掉 `properdocs-theme-readthedocs` 和 `babel`

这个 pull request 还顺带做了三处切换本身不需要的改动：一行给编辑器补全用的 `$schema` 注释，修正 `site_description`，以及给搜索插件设置 `min_search_length: 2`，让 `US` 这样的两字母国家代码也能搜到。

### 他们为什么切换 {#why-they-switched}

pull request 里的原话：

> *   **Active maintenance:** ProperDocs has not released since `1.6.7` (March
>     2026), whereas MkDocs NG is actively maintained with ongoing Python 3.15,
>     security, and performance updates.
> *   **Drop-in ecosystem compatibility:** Restores standard `mkdocs` CLI and
>     `mkdocs.yml` conventions, drops separate `properdocs-theme-readthedocs`
>     (and transitive `babel`) dependencies by using the built-in `readthedocs`
>     theme, and bundles `highlight.js` offline.

大意是：ProperDocs 自 1.6.7（2026 年 3 月）以来没有新版本，而 MkDocs NG 持续维护，有 Python 3.15、安全和性能方面的更新；切换后恢复了标准的 `mkdocs` 命令和 `mkdocs.yml`，用内置的 `readthedocs` 主题去掉了 `properdocs-theme-readthedocs`（以及间接依赖的 `babel`），highlight.js 也随站点离线提供。

### 构建时间 {#build-time}

pull request 里报告的 `make doc` 时间，预热一次后各跑 3 次，CPython 3.15.0b4：

环境 | ProperDocs 1.6.7 | MkDocs NG 1.12.0
--- | --- | ---
WSL | 10.7 秒 | 9.7 秒
Windows | 11.1 秒 | 10.7 秒

我们在一台 4 核 Linux 机器上用 Python 3.13 构建切换前的提交，预热一次后各跑 3 次取平均，两者都是 14.5 秒。大部分时间花在 `mkdocstrings` 上。

### 构建出的站点 {#the-built-site}

我们把切换前的提交分别用 ProperDocs 1.6.7 和 MkDocs NG 1.12.0、用同一个配置文件构建，再比较输出。两边都是 306 个页面、4,939 条搜索索引，页面内容相同。差别就是[构建出的站点有什么不同](#what-changes-in-the-built-site)里列出的那几项。

### 在 Read the Docs 上 {#on-read-the-docs}

切换前，Read the Docs 的[构建日志][rtd-before]（2026-12-12）显示运行的命令是 `uv run --no-sync mkdocs build --config-file .properdocs.yml`，并且出现了 `mkdocs-gen-files` 和 `mkdocs-literate-nav` 在 MkDocs（而不是 ProperDocs）下运行时打印的警告：发布出去的站点其实是由 MkDocs 1.6.1 构建的，它是 `mkdocstrings`、`mkdocs-gen-files` 和 `mkdocs-literate-nav` 装进来的。切换后，同一条命令配上 `mkdocs.yml` 运行的是 MkDocs NG，[构建日志][rtd-after]里也没有了这条警告。

## 切换回去 {#switching-back}

要切回去，把步骤反过来做：安装 `properdocs` 和站点用到的主题包，把 `mkdocs.yml` 改回 `properdocs.yml` 或者保持不变（ProperDocs 也读 `mkdocs.yml`），然后用 `properdocs` 命令代替 `mkdocs`。站点不需要别的改动，除非你开始用了 ProperDocs 没有的功能，例如 [`llms_txt`](https://mkdocs-ng.org/user-guide/configuration/#llmstxt)（英文）插件或[多语言站点](https://mkdocs-ng.org/user-guide/multi-language-sites/)（英文）。

## 来源 {#sources}

*   ProperDocs：[发布历史](https://pypi.org/project/properdocs/#history)、[提交记录](https://github.com/properdocs/properdocs/commits/master/)、[pull request](https://github.com/properdocs/properdocs/pulls)、[发布说明](https://properdocs.org/about/release-notes/)，以及 1.6.7 的源代码。
*   MkDocs NG：[发布历史](https://pypi.org/project/mkdocs-ng/#history)和[发布说明](https://mkdocs-ng.org/about/release-notes/)（英文）。
*   holidays：[pull request #4537][holidays-pr] 和它的提交 [`00f6e96`](https://github.com/vacanza/holidays/commit/00f6e96b99c09ad4b80f004bce0ccec8442f64b2)，以及切换[前][rtd-before]和切换[后][rtd-after]的 Read the Docs 构建日志。

[ProperDocs]: https://properdocs.org/
[open an issue]: https://github.com/mkdocs-ng/mkdocs/issues
[text fragment]: https://developer.mozilla.org/zh-CN/docs/Web/URI/Reference/Fragment/Text_fragments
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
