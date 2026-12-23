from __future__ import annotations

import errno
import functools
import io
import ipaddress
import logging
import mimetypes
import os
import os.path
import pathlib
import posixpath
import re
import socket
import socketserver
import string
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
import wsgiref.simple_server
import wsgiref.util
from html import unescape as html_unescape
from typing import TYPE_CHECKING, Any, BinaryIO

import watchdog.events
import watchdog.observers.polling

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

_SCRIPT_TEMPLATE_STR = """
var livereload = function(epoch, requestId) {
    var req, timeout;

    var poll = function() {
        req = new XMLHttpRequest();
        req.onloadend = function() {
            if (parseFloat(this.responseText) > epoch) {
                location.reload();
            } else {
                timeout = setTimeout(poll, this.status === 200 ? 0 : 3000);
            }
        };
        req.open("GET", "/livereload/" + epoch + "/" + requestId);
        req.send();
    }

    var stop = function() {
        if (req) {
            req.abort();
        }
        if (timeout) {
            clearTimeout(timeout);
        }
        req = timeout = undefined;
    };

    window.addEventListener("load", function() {
        if (document.visibilityState === "visible") {
            poll();
        }
    });
    window.addEventListener("visibilitychange", function() {
        if (document.visibilityState === "visible") {
            poll();
        } else {
            stop();
        }
    });
    window.addEventListener("beforeunload", stop);

    console.log('Enabled live reload');
}
livereload(${epoch}, ${request_id});
"""
_SCRIPT_TEMPLATE = string.Template(_SCRIPT_TEMPLATE_STR)


class _LoggerAdapter(logging.LoggerAdapter):
    def process(self, msg: str, kwargs: dict) -> tuple[str, dict]:  # type: ignore[override]
        return time.strftime("[%H:%M:%S] ") + msg, kwargs


log = _LoggerAdapter(logging.getLogger(__name__), {})


def _normalize_mount_path(mount_path: str) -> str:
    """Ensure the mount path starts and ends with a slash."""
    return ("/" + mount_path.lstrip("/")).rstrip("/") + "/"


def _serve_url(host: str, port: int, path: str) -> str:
    return f"http://{host}:{port}{_normalize_mount_path(path)}"


# Addresses that listen on every network interface.
_WILDCARD_HOSTS = frozenset(["", "0.0.0.0", "::"])

# The port forwarding of cloud development environments, whose names nobody
# else can point at 127.0.0.1.
_FORWARDING_DOMAINS = (".app.github.dev", ".githubpreview.dev", ".gitpod.io")


def _host_name(host_header: str) -> str:
    """The host name of a `Host` header, in lower case and without the port."""
    host = host_header.strip().lower()
    if host.startswith("["):  # [::1]:8000
        end = host.find("]")
        return host[1:end] if end > 0 else host
    if host.count(":") == 1:
        host = host.partition(":")[0]
    return host.rstrip(".")


def _allowed_hosts(host: str, extra: Iterable[str]) -> frozenset[str] | None:
    """
    The host names that the server answers requests for, besides IP addresses
    and `localhost`; or None to answer every request.

    A web page can't read the responses of another server, unless its own host
    name is made to point at that server: a page from `attacker.example` that
    then points that name at 127.0.0.1 can read the preview of unpublished docs
    (DNS rebinding). Checking the `Host` header stops it.
    """
    names = {_host_name(name) if name != "*" else name for name in extra}
    names.discard("")
    if "*" in names or host in _WILDCARD_HOSTS:
        # Listening on every interface: other machines reach the server by
        # names it can't know.
        return None
    names.add(_host_name(host))
    names.update(_FORWARDING_DOMAINS)
    return frozenset(names)


class LiveReloadServer(socketserver.ThreadingMixIn, wsgiref.simple_server.WSGIServer):
    daemon_threads = True
    poll_response_timeout = 60

    def __init__(
        self,
        builder: Callable[[], None],
        host: str,
        port: int,
        root: str,
        mount_path: str = "/",
        polling_interval: float = 0.5,
        shutdown_delay: float = 0.25,
        allowed_hosts: Iterable[str] = (),
    ) -> None:
        self.builder = builder
        try:
            if isinstance(ipaddress.ip_address(host), ipaddress.IPv6Address):
                self.address_family = socket.AF_INET6
        except Exception:
            pass
        self.root = os.path.abspath(root)
        self._host = host
        self._bound = False
        self.mount_path = _normalize_mount_path(mount_path)
        self.url = _serve_url(host, port, mount_path)
        # Host names to answer requests for, or None for all, see `_allowed_hosts`.
        self.allowed_hosts = _allowed_hosts(host, allowed_hosts)
        self.build_delay = 0.1
        self.shutdown_delay = shutdown_delay
        # To allow custom error pages.
        self.error_handler: Callable[[int], bytes | None] = lambda code: None

        super().__init__((host, port), _Handler, bind_and_activate=False)
        self.set_app(self.serve_request)

        self._wanted_epoch = (
            _timestamp()
        )  # The version of the site that started building.
        self._visible_epoch = (
            self._wanted_epoch
        )  # Latest fully built version of the site.
        self._epoch_cond = (
            threading.Condition()
        )  # Must be held when accessing _visible_epoch.

        self._want_rebuild: bool = False
        self._rebuild_cond = (
            threading.Condition()
        )  # Must be held when accessing _want_rebuild.

        self._shutdown = False
        self.serve_thread = threading.Thread(
            target=lambda: self.serve_forever(shutdown_delay)
        )
        self.observer = watchdog.observers.polling.PollingObserver(
            timeout=polling_interval
        )

        self._watched_paths: dict[str, int] = {}
        self._watch_refs: dict[str, Any] = {}

    def watch(self, path: str, func: None = None, *, recursive: bool = True) -> None:
        """Add the 'path' to watched paths, call the function and reload when any file changes under it."""
        path = os.path.abspath(path)
        if not (func is None or func is self.builder):  # type: ignore[unreachable]
            raise TypeError("Plugins can no longer pass a 'func' parameter to watch().")

        if path in self._watched_paths:
            self._watched_paths[path] += 1
            return
        self._watched_paths[path] = 1

        def callback(event):
            if event.is_directory:
                return
            # Ignore hidden files and editor temporary/backup files:
            # - .dotfiles (vim swap .foo.md.swp, .foo.md.swo, .foo.md.swn, etc.)
            # - files ending with ~ (editor backup)
            # - #files# matching Emacs auto-save pattern
            name = os.path.basename(event.src_path)
            if (
                name.startswith(".")
                or name.endswith("~")
                or (name.startswith("#") and name.endswith("#"))
            ):
                return
            log.debug(str(event))
            with self._rebuild_cond:
                self._want_rebuild = True
                self._rebuild_cond.notify_all()

        handler = watchdog.events.FileSystemEventHandler()
        handler.on_any_event = callback  # type: ignore[method-assign]
        log.debug(f"Watching '{path}'")
        self._watch_refs[path] = self.observer.schedule(
            handler, path, recursive=recursive
        )

    def unwatch(self, path: str) -> None:
        """Stop watching file changes for path. Raises if there was no corresponding `watch` call."""
        path = os.path.abspath(path)

        self._watched_paths[path] -= 1
        if self._watched_paths[path] <= 0:
            self._watched_paths.pop(path)
            self.observer.unschedule(self._watch_refs.pop(path))

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # pragma: no cover
            # On Windows, SO_REUSEADDR lets a second server bind a port that is
            # already in use, so it would never notice the port is busy.
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
        self._bound = True
        self.url = _serve_url(self._host, self.server_address[1], self.mount_path)

    def bind(self, *, try_next_ports: int = 0) -> int:
        """
        Bind the server's address and return the port it got.

        If the port is in use, try up to `try_next_ports` following ports.
        """
        port = self.server_address[1]
        for attempt in range(try_next_ports + 1):
            self.server_address = (self._host, port + attempt)
            try:
                self.server_bind()
            except OSError as e:
                if e.errno != errno.EADDRINUSE or attempt == try_next_ports:
                    self.server_close()
                    raise
                self.socket.close()
                self.socket = socket.socket(self.address_family, self.socket_type)
            else:
                if attempt:
                    log.warning(
                        f"Port {port} is in use, so serving on port {port + attempt} instead."
                    )
                break
        return self.server_address[1]

    def serve(self, *, open_in_browser=False):
        if not self._bound:
            self.server_bind()
        self.server_activate()

        if self._watched_paths:
            self.observer.start()

            paths_str = ", ".join(
                f"'{_try_relativize_path(path)}'" for path in self._watched_paths
            )
            log.info(f"Watching paths for changes: {paths_str}")

        if open_in_browser:
            log.info(f"Serving on {self.url} and opening it in a browser")
        else:
            log.info(f"Serving on {self.url}")
        self.serve_thread.start()
        if open_in_browser:
            webbrowser.open(self.url)

        self._build_loop()

    def _build_loop(self):
        while True:
            with self._rebuild_cond:
                while not self._rebuild_cond.wait_for(
                    lambda: self._want_rebuild or self._shutdown,
                    timeout=self.shutdown_delay,
                ):
                    # We could have used just one wait instead of a loop + timeout, but we need
                    # occasional breaks, otherwise on Windows we can't receive KeyboardInterrupt.
                    pass
                if self._shutdown:
                    break
                log.info("Detected file changes")
                while self._rebuild_cond.wait(timeout=self.build_delay):
                    log.debug("Waiting for file changes to stop happening")

                self._wanted_epoch = _timestamp()
                self._want_rebuild = False

            try:
                self.builder()
            except Exception as e:
                if isinstance(e, SystemExit):
                    print(e, file=sys.stderr)  # noqa: T201
                else:
                    traceback.print_exc()
                log.error(
                    "An error happened during the rebuild. The server will appear stuck until build errors are resolved."
                )
                continue

            with self._epoch_cond:
                log.info("Reloading browsers")
                self._visible_epoch = self._wanted_epoch
                self._epoch_cond.notify_all()

    def shutdown(self, wait=False) -> None:
        self.observer.stop()
        with self._rebuild_cond:
            self._shutdown = True
            self._rebuild_cond.notify_all()

        if self.serve_thread.is_alive():
            super().shutdown()
        self.server_close()
        if wait:
            self.serve_thread.join()
            self.observer.join()

    def _host_allowed(self, host_header: str | None) -> bool:
        if self.allowed_hosts is None or not host_header:
            return True
        name = _host_name(host_header)
        if name == "localhost" or name.endswith(".localhost"):
            return True
        try:
            ipaddress.ip_address(name.partition("%")[0])
            return True  # An address can't be pointed elsewhere.
        except ValueError:
            pass
        return any(
            name == allowed[1:] or name.endswith(allowed)
            if allowed.startswith(".")
            else name == allowed
            for allowed in self.allowed_hosts
        )

    @classmethod
    @functools.lru_cache  # Once for each host name.
    def _log_refused_host(cls, name: str) -> None:
        log.warning(
            f"Refused requests for the host '{name}'. If you open the site "
            f"through that name, run 'mkdocs serve --allowed-host {name}' or add "
            "it to 'dev_allowed_hosts' in mkdocs.yml."
        )

    def serve_request(self, environ, start_response) -> Iterable[bytes]:
        host_header = environ.get("HTTP_HOST")
        if not self._host_allowed(host_header):
            name = _host_name(host_header or "")
            self._log_refused_host(name)
            body = (
                f"403 Forbidden: 'mkdocs serve' doesn't answer requests for the "
                f"host '{name}', which could be a web page reading your preview. "
                f"If you opened the site through that name, run 'mkdocs serve "
                f"--allowed-host {name}' or add it to 'dev_allowed_hosts' in "
                "mkdocs.yml.\n"
            ).encode()
            start_response(
                "403 Forbidden",
                [
                    ("Content-Type", "text/plain; charset=utf-8"),
                    ("Content-Length", str(len(body))),
                ],
            )
            return [body]
        try:
            result = self._serve_request(environ, start_response)
        except Exception:
            code = 500
            msg = "500 Internal Server Error"
            log.exception(msg)
        else:
            if result is not None:
                return result
            code = 404
            msg = "404 Not Found"

        error_content = None
        try:
            error_content = self.error_handler(code)
        except Exception:
            log.exception("Failed to render an error message!")
        if error_content is None:
            error_content = msg.encode()

        start_response(msg, [("Content-Type", "text/html")])
        return [error_content]

    def _serve_request(self, environ, start_response) -> Iterable[bytes] | None:
        # https://bugs.python.org/issue16679
        # https://github.com/bottlepy/bottle/blob/f9b1849db4/bottle.py#L984
        path = environ["PATH_INFO"].encode("latin-1").decode("utf-8", "ignore")

        if path.startswith("/livereload/"):
            if m := re.fullmatch(r"/livereload/([0-9]+)/[0-9]+", path):
                epoch = int(m[1])
                start_response("200 OK", [("Content-Type", "text/plain")])

                def condition():
                    return self._visible_epoch > epoch

                with self._epoch_cond:
                    if not condition():
                        # Stall the browser, respond as soon as there's something new.
                        # If there's not, respond anyway after a minute.
                        self._log_poll_request(
                            environ.get("HTTP_REFERER"), request_id=path
                        )
                        self._epoch_cond.wait_for(
                            condition, timeout=self.poll_response_timeout
                        )
                    return [b"%d" % self._visible_epoch]

        if (path + "/").startswith(self.mount_path):
            rel_file_path = path[len(self.mount_path) :]

            if path.endswith("/"):
                rel_file_path += "index.html"
            # Prevent directory traversal - normalize the path.
            rel_file_path = posixpath.normpath("/" + rel_file_path).lstrip("/")
            file_path = _file_in_root(self.root, rel_file_path)
            if file_path is None:
                return None  # Not found
        elif path == "/":
            start_response(
                "302 Found", [("Location", urllib.parse.quote(self.mount_path))]
            )
            return []
        else:
            return None  # Not found

        # Wait until the ongoing rebuild (if any) finishes, so we're not serving a half-built site.
        with self._epoch_cond:
            self._epoch_cond.wait_for(lambda: self._visible_epoch == self._wanted_epoch)
            epoch = self._visible_epoch

        try:
            file: BinaryIO = open(file_path, "rb")
        except OSError:
            if not path.endswith("/") and os.path.isfile(
                os.path.join(file_path, "index.html")
            ):
                # Redirect to the normalized path: the raw one can start with
                # "//", which browsers read as another host.
                location = self.mount_path + rel_file_path
                if not location.endswith("/"):  # "/sub" has rel_file_path "".
                    location += "/"
                start_response(
                    "302 Found", [("Location", urllib.parse.quote(location))]
                )
                return []
            return None  # Not found

        if file_path.endswith(".html") and _wants_markdown(
            environ.get("HTTP_ACCEPT", "")
        ):
            # Content negotiation: an agent that asks for Markdown gets the
            # Markdown version that the page names in its <head>, if any.
            with file:
                content = file.read()
            file = io.BytesIO(content)
            if markdown_path := self._markdown_alternate(content, rel_file_path):
                with open(markdown_path, "rb") as f:
                    markdown = f.read()
                start_response(
                    "200 OK",
                    [
                        ("Content-Type", "text/markdown; charset=utf-8"),
                        ("Content-Length", str(len(markdown))),
                        ("Vary", "Accept"),
                    ],
                )
                return [markdown]

        if self._watched_paths and file_path.endswith(".html"):
            with file:
                content = file.read()
            content = self._inject_js_into_html(content, epoch)
            file = io.BytesIO(content)
            content_length = len(content)
        else:
            content_length = os.path.getsize(file_path)

        content_type = self._guess_type(file_path)
        start_response(
            "200 OK",
            [("Content-Type", content_type), ("Content-Length", str(content_length))],
        )
        return wsgiref.util.FileWrapper(file)

    def _markdown_alternate(self, html: bytes, rel_file_path: str) -> str | None:
        """The file of the Markdown version that the page links to, if any."""
        head = html[: html.find(b"</head>")].decode("utf-8", "ignore")
        for tag in re.findall(r"<link\b[^>]*>", head, flags=re.IGNORECASE):
            if "alternate" not in tag or "text/markdown" not in tag:
                continue
            if not (m := re.search(r"""href=["']([^"']+)["']""", tag)):
                continue
            url = urllib.parse.urlsplit(html_unescape(m[1]))
            path = urllib.parse.unquote(url.path)
            if url.scheme or url.netloc or path.startswith("/"):
                # An absolute link: only one inside the served site counts.
                if not (path + "/").startswith(self.mount_path):
                    return None
                path = path[len(self.mount_path) :]
            else:
                path = posixpath.join(posixpath.dirname(rel_file_path), path)
            path = posixpath.normpath("/" + path).lstrip("/")
            file_path = _file_in_root(self.root, path)
            if file_path and os.path.isfile(file_path):
                return file_path
            return None
        return None

    def _inject_js_into_html(self, content, epoch):
        try:
            body_end = content.rindex(b"</body>")
        except ValueError:
            body_end = len(content)
        # The page will reload if the livereload poller returns a newer epoch than what it knows.
        # The other timestamp becomes just a unique identifier for the initiating page.
        script = _SCRIPT_TEMPLATE.substitute(epoch=epoch, request_id=_timestamp())
        return b"%b<script>%b</script>%b" % (
            content[:body_end],
            script.encode(),
            content[body_end:],
        )

    @classmethod
    @functools.lru_cache  # "Cache" to not repeat the same message for the same browser tab.
    def _log_poll_request(cls, url, request_id):
        log.info(f"Browser connected: {url}")

    @classmethod
    def _guess_type(cls, path):
        # MkDocs only ensures a few common types (as seen in livereload_tests.py::test_mime_types).
        # Other uncommon types will not be accepted.
        if path.endswith((".js", ".JS", ".mjs")):
            return "application/javascript"
        if path.endswith(".gz"):
            return "application/gzip"

        guess, _ = mimetypes.guess_type(path)
        if guess:
            return guess
        return "application/octet-stream"


class _Handler(wsgiref.simple_server.WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        # A refused host name is logged once by the server, not for every request.
        level = logging.DEBUG if str(code) in ("200", "403") else logging.WARNING
        log.log(level, f'"{self.requestline}" code {code}')

    def log_message(self, format, *args):
        log.debug(format, *args)


def _wants_markdown(accept: str) -> bool:
    """Whether an Accept header prefers `text/markdown` to HTML."""
    quality: dict[str, float] = {}
    for item in accept.split(","):
        media_type, *params = (part.strip() for part in item.split(";"))
        q = 1.0
        for param in params:
            name, _, value = param.partition("=")
            if name.strip().lower() == "q":
                try:
                    q = float(value)
                except ValueError:
                    q = 0.0
        quality[media_type.lower()] = q
    markdown = quality.get("text/markdown", 0.0)
    html = max(quality.get(t, 0.0) for t in ("text/html", "text/*", "*/*"))
    return markdown > 0 and markdown >= html


def _file_in_root(root: str, rel_path: str, path_module: Any = os.path) -> str | None:
    """
    Return the path of `rel_path` inside `root`, or None if it points outside it.

    `rel_path` is already normalized with '/' separators, but on Windows a
    backslash or a drive (`C:/Windows`) can still take it out of `root`.
    """
    if "\0" in rel_path:
        return None
    file_path = path_module.normpath(path_module.join(root, rel_path))
    try:
        if path_module.commonpath([root, file_path]) != path_module.normpath(root):
            return None
    except ValueError:  # Paths on different drives.
        return None
    return file_path


def _timestamp() -> int:
    return round(time.monotonic() * 1000)


def _try_relativize_path(path: str) -> str:
    """Make the path relative to current directory if it's under that directory."""
    p = pathlib.Path(path)
    try:
        p = p.relative_to(os.getcwd())
    except ValueError:
        pass
    return str(p)
