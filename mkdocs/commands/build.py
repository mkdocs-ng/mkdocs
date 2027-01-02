from __future__ import annotations

import gzip
import logging
import os
import time
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlsplit

import jinja2
from jinja2.exceptions import TemplateNotFound

import mkdocs
from mkdocs import languages, utils
from mkdocs.exceptions import Abort, BuildError
from mkdocs.structure import disk_cache, prerender, render_cache
from mkdocs.structure.files import (
    File,
    Files,
    InclusionLevel,
    get_files,
    set_exclusions,
)
from mkdocs.structure.nav import (
    Navigation,
    get_navigation,
    set_section_titles_from_index_pages,
)
from mkdocs.structure.pages import Page
from mkdocs.utils import DuplicateFilter  # noqa: F401 - legacy re-export
from mkdocs.utils import output, templates

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mkdocs.config.defaults import MkDocsConfig


log = logging.getLogger(__name__)


def get_context(
    nav: Navigation,
    files: Sequence[File] | Files,
    config: MkDocsConfig,
    page: Page | None = None,
    base_url: str = "",
) -> templates.TemplateContext:
    """Return the template context for a given page or template."""
    if page is not None:
        base_url = utils.get_relative_url(".", page.url)

    extra_javascript = [
        utils.normalize_url(str(script), page, base_url)
        for script in config.extra_javascript
    ]
    extra_css = [utils.normalize_url(path, page, base_url) for path in config.extra_css]

    if isinstance(files, Files):
        files = files.documentation_pages()

    switcher = getattr(config, "_language_switcher", None)
    return templates.TemplateContext(
        nav=nav,
        pages=files,
        base_url=base_url,
        extra_css=extra_css,
        extra_javascript=extra_javascript,
        mkdocs_version=mkdocs.__version__,
        build_date_utc=utils.get_build_datetime(),
        config=config,
        page=page,
        i18n=switcher.context(page) if switcher is not None else None,
    )


def _set_alternate(config: MkDocsConfig, i18n: dict | None) -> None:
    """Point `extra.alternate` at this page in each language, unless the config sets it."""
    switcher = getattr(config, "_language_switcher", None)
    if switcher is not None and switcher.auto_alternate and i18n is not None:
        config.extra["alternate"] = switcher.alternate(i18n)


def _build_template(
    name: str,
    template: jinja2.Template,
    files: Files,
    config: MkDocsConfig,
    nav: Navigation,
) -> str:
    """Return rendered output for given template as a string."""
    # Run `pre_template` plugin events.
    template = config.plugins.on_pre_template(
        template, template_name=name, config=config
    )

    if utils.is_error_template(name):
        # Force absolute URLs in the nav of error pages and account for the
        # possibility that the docs root might be different than the server root.
        # See https://github.com/mkdocs-ng/mkdocs/issues/77.
        # However, if site_url is not set, assume the docs root and server root
        # are the same. See https://github.com/mkdocs-ng/mkdocs/issues/1598.
        base_url = urlsplit(config.site_url or "/").path
    else:
        base_url = utils.get_relative_url(".", name)

    context = get_context(nav, files, config, base_url=base_url)
    _set_alternate(config, context.get("i18n"))

    # Run `template_context` plugin events.
    context = config.plugins.on_template_context(
        context, template_name=name, config=config
    )

    output = template.render(context)

    # Run `post_template` plugin events.
    output = config.plugins.on_post_template(output, template_name=name, config=config)

    return output


def _build_theme_template(
    template_name: str,
    env: jinja2.Environment,
    files: Files,
    config: MkDocsConfig,
    nav: Navigation,
) -> None:
    """Build a template using the theme environment."""
    log.debug(f"Building theme template: {template_name}")

    try:
        template = env.get_template(template_name)
    except TemplateNotFound:
        log.warning(
            f"Template skipped: '{template_name}' not found in theme directories."
        )
        return

    output = _build_template(template_name, template, files, config, nav)

    if output.strip():
        output_path = os.path.join(config.site_dir, template_name)
        utils.write_file(output.encode("utf-8"), output_path)

        if template_name == "sitemap.xml":
            log.debug(f"Gzipping template: {template_name}")
            gz_filename = f"{output_path}.gz"
            with open(gz_filename, "wb") as f:
                timestamp = utils.get_build_timestamp(
                    pages=[
                        f.page
                        for f in files.documentation_pages()
                        if f.page is not None
                    ]
                )
                with gzip.GzipFile(
                    fileobj=f, filename=gz_filename, mode="wb", mtime=timestamp
                ) as gz_buf:
                    gz_buf.write(output.encode("utf-8"))
    else:
        log.info(f"Template skipped: '{template_name}' generated empty output.")


def _build_extra_template(
    template_name: str, files: Files, config: MkDocsConfig, nav: Navigation
):
    """Build user templates which are not part of the theme."""
    log.debug(f"Building extra template: {template_name}")

    file = files.get_file_from_path(template_name)
    if file is None:
        log.warning(f"Template skipped: '{template_name}' not found in docs_dir.")
        return

    try:
        template = jinja2.Template(file.content_string)
    except Exception as e:
        log.warning(f"Error reading template '{template_name}': {e}")
        return

    output = _build_template(template_name, template, files, config, nav)

    if output.strip():
        utils.write_file(output.encode("utf-8"), file.abs_dest_path)
    else:
        log.info(f"Template skipped: '{template_name}' generated empty output.")


def _populate_page(
    page: Page, config: MkDocsConfig, files: Files, dirty: bool = False
) -> None:
    """Read page content from docs_dir and render Markdown."""
    config._current_page = page
    try:
        # When --dirty is used, only read the page if the file has been modified since the
        # previous build of the output.
        if dirty and not page.file.is_modified():
            return

        # Run the `pre_page` plugin event
        page = config.plugins.on_pre_page(page, config=config, files=files)

        page.read_source(config)
        assert page.markdown is not None

        # Run `page_markdown` plugin events.
        page.markdown = config.plugins.on_page_markdown(
            page.markdown, page=page, config=config, files=files
        )

        page.render(config, files)
        assert page.content is not None

        # Run `page_content` plugin events.
        page.content = config.plugins.on_page_content(
            page.content, page=page, config=config, files=files
        )
    except Exception as e:
        message = f"Error reading page '{page.file.src_uri}':"
        # Prevent duplicated the error message because it will be printed immediately afterwards.
        if not isinstance(e, BuildError):
            message += f" {e}"
        log.error(message)
        raise
    finally:
        config._current_page = None


def _build_page(
    page: Page,
    config: MkDocsConfig,
    doc_files: Sequence[File],
    nav: Navigation,
    env: jinja2.Environment,
    dirty: bool = False,
    excluded: bool = False,
) -> None:
    """Pass a Page to theme template and write output to site_dir."""
    config._current_page = page
    try:
        # When --dirty is used, only build the page if the file has been modified since the
        # previous build of the output.
        if dirty and not page.file.is_modified():
            return

        log.debug(f"Building page {page.file.src_uri}")

        # Activate page. Signals to theme that this is the current page.
        page.active = True

        context = get_context(nav, doc_files, config, page)
        _set_alternate(config, context.get("i18n"))

        # Allow 'template:' override in md source files.
        template = env.get_template(page.meta.get("template", "main.html"))

        # Run `page_context` plugin events.
        context = config.plugins.on_page_context(
            context, page=page, config=config, nav=nav, env=env
        )

        if excluded:
            page.content = (
                '<div class="mkdocs-draft-marker" title="This page will not be included into the built site.">'
                "DRAFT"
                "</div>" + (page.content or "")
            )

        # During `mkdocs serve`, reuse the HTML of a page whose template context
        # is the same as in the previous rebuild.
        site_output = utils.output.active
        cache = render_cache.active if site_output is not None and not dirty else None
        key = cache.page_key(page, context, template, env) if cache else None
        cached = cache.get_page(key) if cache and key else None
        # Without `post_page` events, the output file holds the theme's HTML.
        keep = (
            site_output.keep
            if site_output is not None
            and site_output.building
            and not config.plugins.events["post_page"]
            else None
        )
        if (
            cached is not None
            and cached.digest is not None
            and keep is not None
            and keep(page.file.abs_dest_path, cached.digest)
        ):
            # The file already holds this HTML.
            return

        # Render the template.
        output = cached.html if cached is not None else None
        rendered = output is None
        if output is None:
            output = template.render(context)
            if cache and key and keep is None:
                cache.set_page(key, html=output)

        # Run `post_page` plugin events.
        output = config.plugins.on_post_page(output, page=page, config=config)

        # Write the output file.
        if output.strip():
            utils.write_file(
                output.encode("utf-8", errors="xmlcharrefreplace"),
                page.file.abs_dest_path,
            )
            if rendered and cache and key and keep and site_output is not None:
                # Next time, the file itself is the cached HTML.
                digest = site_output.digest(page.file.abs_dest_path)
                if digest is not None:
                    cache.set_page(key, digest=digest)
        else:
            log.info(f"Page skipped: '{page.file.src_uri}'. Generated empty output.")

    except Exception as e:
        message = f"Error building page '{page.file.src_uri}':"
        # Prevent duplicated the error message because it will be printed immediately afterwards.
        if not isinstance(e, BuildError):
            message += f" {e}"
        log.error(message)
        raise
    finally:
        # Deactivate page
        page.active = False
        config._current_page = None


def build(
    config: MkDocsConfig, *, serve_url: str | None = None, dirty: bool = False
) -> None:
    """
    Perform a full site build.

    For a multi-language site, `config` is the config of the default language,
    and every language is built: each with its own config, loaded from the
    same source with the overrides of that language.
    """
    if not config.get("languages"):
        _build(config, serve_url=serve_url, dirty=dirty)
        return

    # During `mkdocs serve`, the languages count as one build of the site
    # directory, so that building one doesn't remove the files of the others.
    site_output = None if dirty else output.active
    if site_output is not None:
        site_output.start_languages(config.site_dir)
    success = False
    try:
        _build_languages(config, serve_url=serve_url, dirty=dirty)
        success = True
    finally:
        if site_output is not None:
            site_output.end_languages(success=success)


def _build_languages(
    config: MkDocsConfig, *, serve_url: str | None, dirty: bool
) -> None:
    selected = config._build_languages
    for lang in config["languages"]:
        if selected and lang.code not in selected:
            continue
        lang_serve_url = (
            languages.language_site_url(serve_url, lang) if serve_url else None
        )
        if lang.code == config._language_code:
            log.info(f"Building language: {lang.code}")
            _build(config, serve_url=lang_serve_url, dirty=dirty)
            continue
        lang_config = languages.load_language_config(config, lang.code)
        if lang_serve_url:
            lang_config.site_url = lang_serve_url
        # Plugins shared with the default language's config (the ones that
        # have `on_startup`) are already started.
        started = {id(p) for p in config.plugins.values()}
        new_plugins = [p for p in lang_config.plugins.values() if id(p) not in started]
        command = "serve" if serve_url else "build"
        for plugin in new_plugins:
            if hasattr(plugin, "on_startup"):
                plugin.on_startup(command=command, dirty=dirty)
        try:
            log.info(f"Building language: {lang.code}")
            _build(lang_config, serve_url=lang_serve_url, dirty=dirty)
        finally:
            for plugin in new_plugins:
                if hasattr(plugin, "on_shutdown"):
                    plugin.on_shutdown()


def _build(
    config: MkDocsConfig, *, serve_url: str | None = None, dirty: bool = False
) -> None:
    """Build one site: a single-language site, or one language of a multi-language site."""
    logger = logging.getLogger("mkdocs")

    # Add CountHandler for strict mode
    warning_counter = utils.CountHandler()
    warning_counter.setLevel(logging.WARNING)
    if config.strict:
        logging.getLogger("mkdocs").addHandler(warning_counter)

    inclusion = InclusionLevel.is_in_serve if serve_url else InclusionLevel.is_included

    # During `mkdocs serve`, keep the site directory between rebuilds. A build
    # that a plugin runs inside another one cleans it as usual.
    site_output = None if dirty else output.active
    keep_site_dir = site_output is not None and site_output.start_build(config.site_dir)
    success = False

    try:
        start = time.monotonic()

        # Run `config` plugin events.
        config = config.plugins.on_config(config)
        languages.settle_site_url(config)

        # Run `pre_build` plugin events.
        config.plugins.on_pre_build(config=config)

        if not dirty and keep_site_dir:
            # Unchanged files are kept, stale ones removed at the end.
            pass
        elif not dirty:
            log.info("Cleaning site directory")
            utils.clean_directory(config.site_dir)
        else:  # pragma: no cover
            # Warn user about problems that may occur with --dirty option
            log.warning(
                "A 'dirty' build is being performed, this will likely lead to inaccurate navigation and other"
                " links within your site. This option is designed for site development purposes only."
            )

        if not serve_url:  # pragma: no cover
            log.info(f"Building documentation to directory: {config.site_dir}")
            if dirty and site_directory_contains_stale_files(config.site_dir):
                log.info(
                    "The directory contains stale files. Use --clean to remove them."
                )

        # First gather all data from all files/pages to ensure all data is consistent across all pages.

        if config.get("languages"):
            config._language_switcher = languages.Switcher(config)
        files = get_files(config)
        env = config.theme.get_env()
        if render_cache.active is not None and not dirty:
            render_cache.active.watch_templates(env, config.theme.dirs)
        files.add_files_from_theme(env, config)

        # Run `files` plugin events.
        files = config.plugins.on_files(files, config=config)
        # If plugins have added files but haven't set their inclusion level, calculate it again.
        set_exclusions(files, config)

        nav = get_navigation(files, config, inclusion=inclusion)

        # Run `nav` plugin events.
        nav = config.plugins.on_nav(nav, config=config, files=files)

        log.debug("Reading markdown pages.")
        excluded = []
        doc_pages = files.documentation_pages(inclusion=inclusion)
        # Convert the pages' Markdown in other processes ahead of the build, when
        # the result is sure to be the same.
        workers = 0
        if (
            not dirty
            and prerender.active is None
            # The first build of `mkdocs serve`; later ones mostly reuse pages.
            and (render_cache.active is None or render_cache.active.is_empty())
        ):
            workers = prerender.worker_count(len(doc_pages))
        # Reuse the conversions that an earlier build kept on disk. A build that
        # a plugin runs inside another one doesn't.
        disk = None if dirty else disk_cache.active
        if disk is not None and not disk.start_build(config, len(doc_pages)):
            disk = None
        to_convert: Sequence[File] = doc_pages
        if workers and disk is not None:
            # Only the pages that changed since then are worth a process.
            to_convert = disk.pending(config, files, doc_pages)
            workers = prerender.worker_count(len(to_convert))
        if workers:
            prerender.active = prerender.Prerender(
                config,
                files,
                to_convert,
                workers,
                keep=disk.for_workers(config) if disk is not None else None,
            )
        try:
            for file in doc_pages:
                log.debug(f"Reading: {file.src_uri}")
                if file.page is None and file.inclusion.is_not_in_nav():
                    if serve_url and file.inclusion.is_excluded():
                        excluded.append(urljoin(serve_url, file.url))
                    Page(None, file, config)
                assert file.page is not None
                _populate_page(file.page, config, files, dirty)
        finally:
            if workers and prerender.active is not None:
                prerender.active.close()
                prerender.active = None
            if disk is not None:
                disk.end_build()
        if excluded:
            log.info(
                "The following pages are being built only for the preview "
                "but will be excluded from `mkdocs build` per `draft_docs` config:\n  - "
                + "\n  - ".join(excluded)
            )

        # If the navigation was auto-generated, update section titles to use the
        # index page's title instead of the raw directory name.
        if config.get("nav") is None:
            set_section_titles_from_index_pages(nav.items)

        # Run `env` plugin events.
        env = config.plugins.on_env(env, config=config, files=files)

        # Start writing files to site_dir now that all data is gathered. Note that order matters. Files
        # with lower precedence get written first so that files with higher precedence can overwrite them.

        log.debug("Copying static assets.")
        files.copy_static_files(dirty=dirty, inclusion=inclusion)

        for template in config.theme.static_templates:
            _build_theme_template(template, env, files, config, nav)

        for template in config.extra_templates:
            _build_extra_template(template, files, config, nav)

        log.debug("Building markdown pages.")
        doc_files = files.documentation_pages(inclusion=inclusion)
        for file in doc_files:
            assert file.page is not None
            _build_page(
                file.page,
                config,
                doc_files,
                nav,
                env,
                dirty,
                excluded=file.inclusion.is_excluded(),
            )

        log_level = config.validation.links.anchors
        for file in doc_files:
            assert file.page is not None
            file.page.validate_anchor_links(files=files, log_level=log_level)

        # Run `post_build` plugin events.
        config.plugins.on_post_build(config=config)

        if counts := warning_counter.get_counts():
            msg = ", ".join(f"{v} {k.lower()}s" for k, v in counts)
            raise Abort(f"Aborted with {msg} in strict mode!")

        success = True
        log.info(f"Documentation built in {time.monotonic() - start:.2f} seconds")

    except Exception as e:
        # Run `build_error` plugin events.
        config.plugins.on_build_error(error=e)
        if isinstance(e, BuildError):
            log.error(str(e))
            raise Abort("Aborted with a BuildError!")
        raise

    finally:
        logger.removeHandler(warning_counter)
        prerender.search_texts.clear()
        if site_output is not None:
            site_output.end_build(success=success)


def site_directory_contains_stale_files(site_directory: str) -> bool:
    """Check if the site directory contains stale files from a previous build."""
    return bool(os.path.exists(site_directory) and os.listdir(site_directory))
