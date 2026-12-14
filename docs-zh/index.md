---
template: landing.html
title: MkDocs NG
description: "写 Markdown，出文档。MkDocs NG 是持续维护的 MkDocs 1.x 分支：同样的 mkdocs 命令，同样的 mkdocs.yml，插件和主题照常可用。MkDocs 不维护了，可以直接换成它。"
hero:
  eyebrow: "MkDocs NG"
  title: "写 Markdown，<br>*出文档。*"
  text: "持续维护、插件照常可用的 MkDocs。一个 YAML 文件，就能把 Markdown 变成一个**快速**、**简单**、**好看**的文档站点，部署在任何地方。"
  actions:
    - {text: 如何选择文档工具, link: user-guide/choosing-a-docs-tool/, icon: rocket, primary: true}
    - {text: MkDocs 还在维护吗？, link: user-guide/is-mkdocs-still-maintained/, icon: arrow-right-left}
  install: pip install mkdocs-ng
  code:
    title: mkdocs.yml
    lang: yaml
    content: |
      site_name: 我的项目

      nav:
        - 首页: index.md
        - 指南: guide.md

      theme:
        name: mkdocs    # 或 readthedocs、sumi、material……

      plugins:
        - search
  demo:
    title: docs/getting-started.md
    url: docs.my-project.org/getting-started/
    brand: 我的项目
    nav: [首页, 快速开始, 指南, API 参考, 更新日志]
    current: 快速开始
    markdown: |
      # 快速开始

      安装软件包，构建你的第一个站点。

      > [!NOTE]
      > 你的 `mkdocs.yml`、主题和插件都照常可用。

      1. 安装

          `pip install mkdocs-ng`

      2. 预览

          运行 `mkdocs serve`，边写边看。
      {.steps}
sections:
  - type: stats
    items:
      - {value: "32", label: 实测的插件和主题}
      - {value: "20", label: 修复的上游 bug}
      - {value: "3.10+", label: 支持到 Python 3.15}
      - {value: "0", label: 切换要改的配置}
  - type: features
    eyebrow: 为什么选 MkDocs NG
    title: 文档站点要的一切，一个 YAML 文件搞定。
    items:
      - icon: arrow-right-left
        title: 直接替换 MkDocs 1.6.1
        text: "上游 MkDocs 1.x 自 2024 年 8 月起不再发布。MkDocs NG 延续 1.x，切换只需把 `mkdocs` 换成 `mkdocs-ng`。"
        link: user-guide/is-mkdocs-still-maintained/
      - icon: puzzle
        title: 插件照常可用
        text: 数百个插件和 Markdown 扩展提供 API 文档、博客、重定向、图表等功能。最常用的那些在每次改动时都会实际构建测试。
        link: about/comparison/
      - icon: palette
        title: Material 停止维护之后
        text: "Material for MkDocs 将于 2027-05-05 停止维护。MkDocs NG Material 让站点保持原样，Sumi 是为 MkDocs NG 打造的新主题。"
        link: user-guide/material-end-of-life/
      - icon: sparkles
        title: 也为 AI agent 而写
        text: "每个页面都有 Markdown 副本（包括 Python API 参考），站点还有 `llms.txt`，编程 agent 读文档和人一样方便。"
        link: user-guide/choosing-a-docs-tool/
      - icon: refresh-cw
        title: 边写边预览
        text: "内置开发服务器 `mkdocs serve` 实时显示你正在写的文档，每次保存都会自动刷新浏览器。"
        link: /user-guide/cli/
      - icon: globe
        title: 部署在任何地方
        text: MkDocs NG 生成纯静态站点，可以托管在 GitHub Pages、Read the Docs、Cloudflare Pages 或任何静态服务器上。
        link: /user-guide/deploying-your-docs/
  - type: split
    eyebrow: Sumi 主题
    title: 开箱即好看的文档。
    text: "Sumi 是为 MkDocs NG 打造的主题，本站用的就是它。用 `pip install mkdocs-sumi` 安装。"
    bullets:
      - "搜索即命令面板：<kbd>Ctrl</kbd> <kbd>K</kbd> 搜索所有标题。"
      - 明暗两种模式，字体、图标和搜索都已内置，不依赖 CDN。
      - 用纯 Markdown 写落地页、博客和发布页。
    actions:
      - {text: Sumi 中文文档, link: "https://sumi.mkdocs-ng.org/zh/", primary: true}
      - {text: Material 停止维护之后, link: user-guide/material-end-of-life/}
    image: img/sumi.png
  - type: split
    reverse: true
    eyebrow: 已经在用 MkDocs？
    title: 切换只是换一个包。
    text: "MkDocs NG 保留 `mkdocs` 命令、导入方式和配置。你的插件和主题照常可用，上游一直没修的 bug 也修好了。看看它和[其他替代方案的对比](about/comparison/)。"
    actions:
      - {text: MkDocs 替代方案对比, link: about/comparison/, primary: true}
      - {text: Switching to MkDocs NG（英文）, link: /user-guide/migrating/}
    code:
      title: terminal
      lang: sh
      content: |
        pip install -U mkdocs-ng
        mkdocs --version
        mkdocs serve
  - type: cta
    title: 开始写吧。
    text: MkDocs NG 是免费的开源软件，采用 BSD 2-Clause 许可证。
    actions:
      - {text: Getting Started（英文）, link: /getting-started/, primary: true}
      - {text: 发布说明（英文）, link: /about/release-notes/, icon: scroll-text}
---

MkDocs NG 是持续维护、插件照常可用的 MkDocs。已经有用 MkDocs 构建的站点？
[MkDocs 还在维护吗？](user-guide/is-mkdocs-still-maintained.md)说明了现状和切换方法：
只需换一个包，配置、插件和主题都不变。也可以看看它和[其他替代方案的对比](about/comparison.md)，或者先读[如何选择文档工具](user-guide/choosing-a-docs-tool.md)。

中文文档目前包含这几页，其余页面请看[英文文档](https://mkdocs-ng.org/)。
