from __future__ import annotations

import errno
import io
import ipaddress
import logging
import shutil
import signal
import tempfile
from os.path import isdir, isfile, join
from typing import IO, TYPE_CHECKING
from urllib.parse import urlsplit

from mkdocs import _select_languages
from mkdocs.commands.build import build
from mkdocs.config import load_config
from mkdocs.exceptions import Abort
from mkdocs.livereload import LiveReloadServer, _serve_url
from mkdocs.structure import disk_cache, prerender, render_cache
from mkdocs.utils import output

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mkdocs.config.defaults import MkDocsConfig

log = logging.getLogger(__name__)


_DEFAULT_PORT = 8000
# How many ports after the default one to try when it is already in use.
_PORT_FALLBACKS = 10


class _ShutdownRequested(KeyboardInterrupt):
    pass


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


_WSAEACCES = 10013


def _bind_error(host: str, port: int, error: OSError) -> str:
    address = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    if error.errno == errno.EADDRINUSE:
        return (
            f"Can't serve on {address}: the port is already in use, for example by "
            "another 'mkdocs serve'. Stop that server, or choose another port with "
            f"'--dev-addr {host}:PORT'."
        )
    # Windows reports a reserved or forbidden port as WSAEACCES (WinError 10013).
    if error.errno in (errno.EACCES, _WSAEACCES):
        return (
            f"Can't serve on {address}: permission denied. Ports below 1024 need "
            "administrator rights, and Windows reserves some port ranges for itself "
            "(see 'netsh interface ipv4 show excludedportrange protocol=tcp'). "
            f"Choose another port with '--dev-addr {host}:PORT'."
        )
    if error.errno == errno.EADDRNOTAVAIL:
        return (
            f"Can't serve on {address}: {host} is not an address of this computer. "
            "Use 127.0.0.1 to serve on this computer only, or 0.0.0.0 for every network."
        )
    return f"Can't serve on {address}: {error.strerror or error}"


def serve(
    config_file: str | IO | None = None,
    livereload: bool = True,
    build_type: str | None = None,
    watch_theme: bool = False,
    watch: list[str] = [],
    *,
    open_in_browser: bool = False,
    language: str | Sequence[str] | None = None,
    allowed_hosts: Sequence[str] = (),
    jobs: int | None = None,
    cache: bool = False,
    **kwargs,
) -> None:
    """
    Start the MkDocs development server.

    By default it will serve the documentation on http://localhost:8000/ and
    it will rebuild the documentation and refresh the page automatically
    whenever a file is edited.
    """
    # Create a temporary build directory, and set some options to serve it
    site_dir = tempfile.mkdtemp(prefix="mkdocs_")

    # A config read from stdin or a pipe can't be read again for the rebuilds:
    # keep its text.
    config_text: bytes | None = None
    if (
        config_file is not None
        and not isinstance(config_file, str)
        and not getattr(config_file, "closed", False)
        and not isfile(getattr(config_file, "name", None) or "")
    ):
        config_text = config_file.read()
        if isinstance(config_text, str):
            config_text = config_text.encode("utf-8")

    def get_config():
        config = load_config(
            config_file=io.BytesIO(config_text)
            if config_text is not None
            else config_file,
            site_dir=site_dir,
            **kwargs,
        )
        config.watch.extend(watch)
        _select_languages(config, language)
        return config

    is_clean = build_type == "clean"
    is_dirty = build_type == "dirty"

    config = get_config()
    config.plugins.on_startup(
        command=("build" if is_clean else "serve"), dirty=is_dirty
    )

    host, port = config.dev_addr
    site_url = config.site_url
    mount_path = urlsplit(site_url or "/").path

    def builder(config: MkDocsConfig | None = None):
        log.info("Building documentation...")
        if config is None:
            config = get_config()
            config.site_url = serve_url

        if render_cache.active is not None:
            render_cache.active.start_build()
        build(config, serve_url=None if is_clean else serve_url, dirty=is_dirty)

    server = LiveReloadServer(
        builder=builder,
        host=host,
        port=port,
        root=site_dir,
        mount_path=mount_path,
        allowed_hosts=[*config.dev_allowed_hosts, *allowed_hosts],
    )

    def error_handler(code) -> bytes | None:
        if code in (404, 500):
            error_page = join(site_dir, f"{code}.html")
            if isfile(error_page):
                with open(error_page, "rb") as f:
                    return f.read()
        return None

    server.error_handler = error_handler

    def handle_sigterm(_signum, _frame) -> None:
        raise _ShutdownRequested

    previous_sigterm_handler = signal.signal(signal.SIGTERM, handle_sigterm)
    # Reuse Markdown conversions of unchanged pages between rebuilds, and don't
    # write files again that didn't change. `--clean` builds as `mkdocs build`
    # does, so it also turns these off.
    if not is_clean:
        render_cache.active = render_cache.RenderCache()
        output.active = output.SiteOutput()
    # Start from the conversions that an earlier run kept on disk.
    disk = None
    if cache and not is_dirty and disk_cache.active is None:
        disk = disk_cache.active = disk_cache.DiskCache()

    try:
        try:
            # Bind before the first build, so that the site is built for the
            # port it is served on. A busy default port falls back to the next.
            try:
                port = server.bind(
                    try_next_ports=_PORT_FALLBACKS if port == _DEFAULT_PORT else 0
                )
            except OSError as e:
                raise Abort(_bind_error(host, port, e)) from None
            config.site_url = serve_url = _serve_url(host, port, mount_path)
            if site_url and not _is_loopback(host):
                # Serving to other machines often means `serve` is being used
                # to host the site, where links to the dev server are wrong.
                log.info(
                    f"Pages served by 'mkdocs serve' use {serve_url} instead of "
                    f"site_url ({site_url}) for canonical and other absolute "
                    "links. To publish the site, run 'mkdocs build' and host "
                    "the site directory on a web server."
                )

            # Perform the initial build. Only it converts pages in other
            # processes: the rebuilds mostly reuse them, and run while the
            # server's threads do, which doesn't mix with starting processes.
            previous_jobs, prerender.jobs = prerender.jobs, jobs
            try:
                builder(config)
            finally:
                prerender.jobs = previous_jobs
            if disk is not None:
                # From here on, write what the rebuilds convert when the server
                # stops: a file written while serving could start a rebuild.
                disk.deferred = True

            if livereload:
                # Watch the documentation files, the config files and the theme files.
                server.watch(config.docs_dir)
                for lang in getattr(config, "languages", None) or ():
                    if lang.docs_dir != config.docs_dir:
                        server.watch(lang.docs_dir)
                if config.config_file_path:
                    server.watch(config.config_file_path)
                for path in config._inherited_config_files:
                    server.watch(path)

                if watch_theme:
                    for d in config.theme.dirs:
                        server.watch(d)

                # Run `serve` plugin events.
                server = config.plugins.on_serve(server, config=config, builder=builder)

                for item in config.watch:
                    server.watch(item)

            try:
                server.serve(open_in_browser=open_in_browser)
            except KeyboardInterrupt:
                log.info("Shutting down...")
            finally:
                server.shutdown()
        except _ShutdownRequested:
            log.info("Shutting down...")
    finally:
        server.server_close()
        render_cache.active = None
        output.active = None
        if disk is not None:
            disk_cache.active = None
            disk.flush()
        signal.signal(signal.SIGTERM, previous_sigterm_handler)
        config.plugins.on_shutdown()
        if isdir(site_dir):
            shutil.rmtree(site_dir)
