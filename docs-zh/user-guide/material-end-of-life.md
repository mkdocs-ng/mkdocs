---
description: "Material for MkDocs 将于 2027-05-05 停止维护（End of Life）。之后该换什么主题：MkDocs NG Material、Sumi、Zensical 或 MaterialX，各自适合谁，以及怎么切换。"
---

# Material for MkDocs 停止维护 {#material-for-mkdocs-end-of-life}

Material for MkDocs 不再维护之后，该用什么主题。

---

简短回答：**想让站点保持原样，就换成 MkDocs NG Material，只需在依赖文件里改两行。**
它保留 `material` 主题，2027-05-05 之后继续获得安全和兼容性修复。想要一个更轻、更新、又能读取大部分 Material 配置的主题，用 [Sumi]。如果你准备换一个新的构建工具，并且只用它支持的插件，Zensical 会保留 Material 的外观。

Material for MkDocs 已进入维护模式。维护者宣布它将于 2027-05-05 停止维护，在此之前只提供关键修复和安全更新，9.8.0 版本每次构建都会打印这条通知。过了那一天，站点仍能构建，但 bug 和安全问题不会再修复。

你不必今天就做决定，也不必重写站点。本页列出可行的路，以及每条路适合谁。

本页内容于 2026-11-06 核对，版本号和插件数量于 2026-12-14 核对，见[来源](#sources)。各项目变化很快，请以它们的文档为准。如有错误或过时之处，欢迎[提交 issue][open an issue]。

## 一览 {#at-a-glance}

&nbsp; | 要改什么 | 插件 | 2027-05-05 之后是否维护
--- | --- | --- | ---
继续用 Material 9.8 | 什么都不改 | 所有 MkDocs 插件 | 否
[MkDocs NG Material](#keep-material-with-mkdocs-ng) | 两个包名 | 所有 MkDocs 插件 | 是：安全和兼容性修复
[Zensical] | 构建工具；`mkdocs.yml` 和外观可以保留 | 35 个常用插件，重新实现；其余忽略 | 是
[MaterialX] | 主题包，并加入新功能 | 所有 MkDocs 插件 | 是，由其作者维护
[Sumi] | 主题，运行在 MkDocs NG 上 | 所有 MkDocs 插件 | 是

## 用什么主题替代 Material for MkDocs？ {#which-theme-should-replace-material-for-mkdocs}

*   **想让站点保持原样：** MkDocs NG Material。它就是 Material for MkDocs，主题名仍是 `material`，配置完全相同，作为 MkDocs NG 的一部分维护。只需在依赖文件里改两行，别的都不用动。
*   **准备换新的构建工具，并且 Zensical 支持你用的每个插件：** Zensical，来自
    Material for MkDocs 背后的团队。它读取 `mkdocs.yml` 并保留 Material 的外观。请先查看它的[插件列表][zensical-plugins]：列表里没有的插件以及 `hooks` 不会运行，相关配置会被忽略。
*   **想在 Material 风格的主题上获得新功能：** MaterialX 在 Material for MkDocs 的基础上继续开发自己的功能。它依赖 ProperDocs 和 MkDocs 1.6。
*   **想要一个为 MkDocs NG 打造的更轻的主题：** Sumi 能直接读取大部分 Material 的配置和内容。它的[迁移指南][sumi-migrate]列出了哪些可以直接沿用。也可以先换成
    MkDocs NG Material，以后再迁到 Sumi。
*   **想要一个无需另装的简单主题：** MkDocs NG 自带 `mkdocs` 和 `readthedocs` 两个内置主题。其他第三方主题列在 [Choosing Your Theme](https://mkdocs-ng.org/user-guide/choosing-your-theme/)（英文）和[插件目录](https://catalog.mkdocs-ng.org/)里。和上面几个选项不同，它们不读取 Material 的配置，需要调整 `mkdocs.yml` 和 Material 专用的 Markdown 写法。

## 用 MkDocs NG 继续使用 Material {#keep-material-with-mkdocs-ng}

MkDocs NG 是持续维护的 MkDocs 1.x 分支，MkDocs NG Material（`mkdocs-ng-material`）是随它一起维护的 Material for MkDocs 分支。

*   **站点不变。** `material` 主题名、`mkdocs.yml`、`overrides/`、Markdown 和插件都保持原样。
*   **2027-05-05 之后继续维护。** 在那之前，上游的安全和 bug 修复会随发布移植过来。之后，MkDocs NG Material 会继续获得安全修复，以及针对新版 MkDocs NG、Python、
    Python-Markdown 和 PyMdown Extensions 的兼容性修复。它不加入自己的新功能。
*   **一起测试。** MkDocs NG 的每次改动都会用 Material for MkDocs 和约 30 个常用插件实际构建站点来测试。
*   **支持 Python 3.10 及以上。** Material for MkDocs 9.8 需要 Python 3.11。

### 先试一下 {#try-it-first}

想在改动任何东西之前看看站点能否构建，可以用 [uv] 运行一次。它会把所有东西装进一个用完即弃的环境：

```bash
uvx --from mkdocs-ng --with mkdocs-ng-material --with-requirements requirements.txt mkdocs build --strict
```

把 `--with-requirements` 指向列出你所用插件的文件。

### 切换 {#switch}

1.  在依赖文件里，把 `mkdocs` 换成 `mkdocs-ng`，把 `mkdocs-material` 换成
    `mkdocs-ng-material`：

    ```text
    mkdocs-ng
    mkdocs-ng-material
    ```

    如果用了 `[imaging]` 或 `[recommended]` extras，保留它们：
    `mkdocs-ng-material[imaging]`。

2.  在构建站点的环境里安装：

    ```bash
    pip install -U mkdocs-ng mkdocs-ng-material
    ```

3.  照常构建：

    ```bash
    mkdocs build --strict
    ```

    Material for MkDocs 的停止维护通知不会再出现。

不需要卸载 `mkdocs` 或 `mkdocs-material`。依赖它们的插件可以继续安装它们，
MkDocs NG 和 MkDocs NG Material 会优先生效。CI、Poetry、uv 和 Read the Docs 的写法见
[Switching to MkDocs NG](https://mkdocs-ng.org/user-guide/migrating/)（英文）。

### 切换回去 {#switching-back}

要切回去，把依赖文件里的包名改回 `mkdocs` 和 `mkdocs-material` 并重新安装：

```bash
pip uninstall mkdocs-ng mkdocs-ng-material
pip install --force-reinstall mkdocs mkdocs-material
```

站点本身不需要任何改动。

## 来源 {#sources}

*   Material for MkDocs：[主页][material]（停止维护日期）和
    [9.8.0 发布说明][material-980]。
*   Zensical：[2026 年 11 月 5 日的变化][zensical-changes]和
    [MkDocs 插件支持][zensical-plugins]。
*   MaterialX：[PyPI 页面][materialx-pypi]（10.2.3 版及其依赖）。
*   MkDocs NG Material：[文档][ng-material]和 [PyPI 页面][ng-material-pypi]。
*   [MkDocs 替代方案对比](../about/comparison.md)比较了各个构建工具。

[open an issue]: https://github.com/mkdocs-ng/mkdocs/issues
[Zensical]: https://zensical.org/
[MaterialX]: https://github.com/jaywhj/mkdocs-materialx
[Sumi]: https://sumi.mkdocs-ng.org/zh/
[sumi-migrate]: https://sumi.mkdocs-ng.org/zh/docs/start/migrate/
[uv]: https://docs.astral.sh/uv/
[material]: https://squidfunk.github.io/mkdocs-material/
[material-980]: https://github.com/squidfunk/mkdocs-material/releases/tag/9.8.0
[zensical-changes]: https://zensical.org/upcoming-changes/
[zensical-plugins]: https://zensical.org/docs/compatibility/mkdocs/plugins/
[materialx-pypi]: https://pypi.org/project/mkdocs-materialx/
[ng-material]: https://material.mkdocs-ng.org/
[ng-material-pypi]: https://pypi.org/project/mkdocs-ng-material/
