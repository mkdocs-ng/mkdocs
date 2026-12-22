---
description: "MkDocs 不维护了，用什么？上游 MkDocs 1.x 自 2024 年 8 月起没有新版本，MkDocs 2.0 是无法构建现有站点的重写。这对你的站点意味着什么，以及还在维护的替代方案。"
---

# MkDocs 还在维护吗？ {#is-mkdocs-still-maintained}

MkDocs 的现状，以及它对你的站点意味着什么。

---

简短回答：**上游 MkDocs 1.x 已经不再开发。** 最后一个版本是 2024-08-30 发布的
1.6.1。上游的工作转向了 MkDocs 2.0，这是一次重写，无法构建现有站点。你的站点目前在 1.6.1 上还能继续构建；[MkDocs NG](#what-is-mkdocs-ng) 延续了 1.x，`mkdocs`
命令、`mkdocs.yml`、插件和主题都保持不变。

本页内容于 2026-11-14 核对，版本号于 2026-12-14 核对，依据是各项目在 PyPI 上的发布历史和文档，见[来源](#sources)。如有错误或过时之处，欢迎[提交 issue][open an issue]。

## MkDocs 1.x 现在是什么状态？ {#what-is-the-state-of-mkdocs-1x}

自 2024-08-30 的 1.6.1 之后，MkDocs 1.x 再没有发布过新版本。`pip install mkdocs`
仍然会安装它，为它编写的站点、插件和主题也都还能用。但此后报告的 bug 一直没有修复，而且 1.6.1 声明支持的 Python 版本只到 3.8 至 3.12。上游一直没有修的许多
bug 及其修复，列在 [Fixed Upstream Issues](https://mkdocs-ng.org/about/fixed-upstream-issues/)（英文）里。

## MkDocs 2.0 是什么？ {#what-is-mkdocs-20}

MkDocs 2.0 是一次重写，自 2026-08-28 起以 `mkdocs` 包的预发布版本发布，最新的是
2026-09-15 的 2.0.dev6。它没有配置文件、插件和主题：只用一个 Jinja 模板构建一个
Markdown 文件夹，并且一旦发现 `mkdocs.yml` 就报错退出。现有站点无法用它构建。

因为这些是预发布版本，`pip install mkdocs` 不会安装它们，但 `pip install --pre mkdocs`
和 `uv --prerelease allow` 会。所以在构建站点的环境里不要使用这两种方式。

## 我的站点会构建失败吗？ {#will-my-site-stop-building}

现在不会。只要把 `mkdocs` 固定在 2.0 以下，比如 `mkdocs<2`，站点就会像现在这样继续构建。留在 1.6.1 上得不到的是修复：bug 修复、新 Python 版本的适配，以及
Python-Markdown、Jinja 等依赖库新版本的适配。站点在 1.6.1 上停留得越久，其中某一项把它弄坏的可能就越大。

## Material for MkDocs 还在维护吗？ {#is-material-for-mkdocs-still-maintained}

Material for MkDocs 已进入维护模式，在 2027-05-05 停止维护之前只提供关键修复和安全更新，它的团队现在在开发 Zensical。
[Material for MkDocs 停止维护](material-end-of-life.md)列出了你的选择，其中
MkDocs NG Material 会在那之后继续维护 `material` 主题。

## MkDocs 有哪些替代方案？ {#what-are-the-alternatives-to-mkdocs}

对已有的 MkDocs 站点，可以这样往前走：

项目 | 是什么 | 能运行 MkDocs 插件 | 最新版本
--- | --- | --- | ---
[MkDocs NG](#what-is-mkdocs-ng) | 持续维护的 MkDocs 1.x 分支，仍用 `mkdocs` 命令 | 能 | <!-- latest-release -->
[ProperDocs] | MkDocs 1.6 的分支，使用自己的 `properdocs` 命令 | 能 | 1.6.7 (2026-03-20)
[Zensical] | Material for MkDocs 团队开发的新生成器 | 不能；重新实现了 35 个常用插件 | 0.1.6 (2026-12-08)
MkDocs 1.6.1 | 上游最后一个 1.x 版本 | 能 | 1.6.1 (2024-08-30)

[MkDocs 替代方案对比](../about/comparison.md)有更详细的比较和构建时间，并说明哪种站点适合哪个方案。如果你要为新项目挑选文档工具，见[如何选择文档工具](choosing-a-docs-tool.md)。

## MkDocs NG 是什么？ {#what-is-mkdocs-ng}

MkDocs NG 是持续维护的 MkDocs 1.x 分支，在 PyPI 上的包名是 `mkdocs-ng`。它保留了
`mkdocs` 命令、`mkdocs.yml`、`import mkdocs` 以及插件和主题 API，所以切换只是换一个包：

```bash
pip install mkdocs-ng
```

*   **直接替换 1.6.1。** MkDocs NG 1.7 及以后的版本延续 1.6.1 这条线，内置的
    `mkdocs` 和 `readthedocs` 主题也都包含在内，不用另装主题包。
*   **插件照常可用。** 每次改动都会用约 30 个常用插件、主题和 Markdown 扩展实际构建站点来测试。
*   **定期发布。** 自 2026 年 4 月以来发布了 <!-- release-count --> 个版本，最新一个发布于 <!-- latest-release-date -->，见[发布说明](https://mkdocs-ng.org/about/release-notes/)（英文）。
*   **长期维护。** MkDocs NG 1.x 会持续得到 bug、安全和兼容性修复，没有计划中的终止日期，见 [Versioning and support](https://mkdocs-ng.org/about/release-notes/#versioning-and-support)（英文）。
*   **支持新版 Python。** 支持 Python 3.10 至 3.15。
*   **公开的治理方式。** 谁在维护、如何做决定、维护者离开时怎么办，都写在
    [Governance](https://mkdocs-ng.org/about/governance/)（英文）里。
*   **项目之外也在用。** 用它构建的站点包括 Python 库
    [holidays](https://holidays.readthedocs.io/)、
    [SD.Next](https://vladmandic.github.io/sdnext-docs/)、
    [cstk](https://jotjunior.github.io/cstk/)、
    [Convolver](https://jrp2014.github.io/convolver/)、
    [SlopeCraft](https://slopecraft.rtfd.io/) 的文档，以及 CircleCI API 的
    [circleci-tools](https://github.com/circleci-tools/CircleCI) Kotlin 客户端的文档。

### 先试一下 {#try-it-first}

想在改动任何东西之前看看站点能否构建，可以用 [uv] 运行一次。它会把所有东西装进一个用完即弃的环境：

```bash
uvx --from mkdocs-ng --with-requirements requirements.txt mkdocs build --strict
```

把 `--with-requirements` 指向列出你所用插件的文件。确认没问题后，在依赖文件里把
`mkdocs` 换成 `mkdocs-ng` 即可；CI、Poetry、uv 和 Read the Docs 的写法见[Switching to MkDocs NG](https://mkdocs-ng.org/user-guide/migrating/)（英文）。切换回去也是同样的一行改动。

## 来源 {#sources}

*   PyPI 发布历史：
    [mkdocs](https://pypi.org/project/mkdocs/#history)、
    [mkdocs-ng](https://pypi.org/project/mkdocs-ng/#history)、
    [properdocs](https://pypi.org/project/properdocs/#history)、
    [zensical](https://pypi.org/project/zensical/#history)。
*   MkDocs 2.0：[包说明](https://pypi.org/project/mkdocs/2.0.dev6/)以及 2.0.dev6 的源代码。
*   Material for MkDocs 的维护状态：
    [upcoming changes](https://zensical.org/upcoming-changes/#material-for-mkdocs)。
*   Zensical：
    [MkDocs 插件支持](https://zensical.org/docs/compatibility/mkdocs/plugins/)。

[open an issue]: https://github.com/mkdocs-ng/mkdocs/issues
[ProperDocs]: https://properdocs.org/
[Zensical]: https://zensical.org/
[uv]: https://docs.astral.sh/uv/
