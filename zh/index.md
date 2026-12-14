# 首页

**写 Markdown， *出文档。***

> 持续维护、插件照常可用的 MkDocs。一个 YAML 文件，就能把 Markdown 变成一个**快速**、**简单**、**好看**的文档站点，部署在任何地方。

```sh
pip install mkdocs-ng
```

```yaml title="mkdocs.yml"
site_name: 我的项目

nav:
  - 首页: index.md
  - 指南: guide.md

theme:
  name: mkdocs    # 或 readthedocs、sumi、material……

plugins:
  - search
```

```markdown title="docs/getting-started.md"
# 快速开始

安装软件包，构建你的第一个站点。

> [!NOTE]
> 你的 `mkdocs.yml`、主题和插件都照常可用。

1. 安装

    `pip install mkdocs-ng`

2. 预览

    运行 `mkdocs serve`，边写边看。
{.steps}
```

- [如何选择文档工具](user-guide/choosing-a-docs-tool/)
- [MkDocs 还在维护吗？](user-guide/is-mkdocs-still-maintained/)

- **32** 实测的插件和主题
- **20** 修复的上游 bug
- **3.10+** 支持到 Python 3.15
- **0** 切换要改的配置

## 文档站点要的一切，一个 YAML 文件搞定。

- [**直接替换 MkDocs 1.6.1**](user-guide/is-mkdocs-still-maintained/): 上游 MkDocs 1.x 自 2024 年 8 月起不再发布。MkDocs NG 延续 1.x，切换只需把 `mkdocs` 换成 `mkdocs-ng`。
- [**插件照常可用**](about/comparison/): 数百个插件和 Markdown 扩展提供 API 文档、博客、重定向、图表等功能。最常用的那些在每次改动时都会实际构建测试。
- [**Material 停止维护之后**](user-guide/material-end-of-life/): Material for MkDocs 将于 2027-05-05 停止维护。MkDocs NG Material 让站点保持原样，Sumi 是为 MkDocs NG 打造的新主题。
- [**也为 AI agent 而写**](user-guide/choosing-a-docs-tool/): 每个页面都有 Markdown 副本（包括 Python API 参考），站点还有 `llms.txt`，编程 agent 读文档和人一样方便。
- [**边写边预览**](/user-guide/cli/): 内置开发服务器 `mkdocs serve` 实时显示你正在写的文档，每次保存都会自动刷新浏览器。
- [**部署在任何地方**](/user-guide/deploying-your-docs/): MkDocs NG 生成纯静态站点，可以托管在 GitHub Pages、Read the Docs、Cloudflare Pages 或任何静态服务器上。

## 开箱即好看的文档。

Sumi 是为 MkDocs NG 打造的主题，本站用的就是它。用 `pip install mkdocs-sumi` 安装。

- 搜索即命令面板：Ctrl K 搜索所有标题。
- 明暗两种模式，字体、图标和搜索都已内置，不依赖 CDN。
- 用纯 Markdown 写落地页、博客和发布页。

- [Sumi 中文文档](https://sumi.mkdocs-ng.org/zh/)
- [Material 停止维护之后](user-guide/material-end-of-life/)

## 切换只是换一个包。

MkDocs NG 保留 `mkdocs` 命令、导入方式和配置。你的插件和主题照常可用，上游一直没修的 bug 也修好了。看看它和[其他替代方案的对比](about/comparison/)。

```sh title="terminal"
pip install -U mkdocs-ng
mkdocs --version
mkdocs serve
```

- [MkDocs 替代方案对比](about/comparison/)
- [Switching to MkDocs NG（英文）](/user-guide/migrating/)

## 开始写吧。

MkDocs NG 是免费的开源软件，采用 BSD 2-Clause 许可证。

- [Getting Started（英文）](/getting-started/)
- [发布说明（英文）](/about/release-notes/)

MkDocs NG 是持续维护、插件照常可用的 MkDocs。已经有用 MkDocs 构建的站点？
[MkDocs 还在维护吗？](user-guide/is-mkdocs-still-maintained.md)说明了现状和切换方法：
只需换一个包，配置、插件和主题都不变。也可以看看它和[其他替代方案的对比](about/comparison.md)，或者先读[如何选择文档工具](user-guide/choosing-a-docs-tool.md)。

中文文档目前包含这几页，其余页面请看[英文文档](https://mkdocs-ng.org/)。
