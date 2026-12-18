"""Reads web pages that only appear once their JavaScript runs.

Uses the Edge (or Chrome) already on the PC, unseen and with a blank temporary
profile: none of your sign-ins, cookies or history. She can read, not click.
"""
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MOST_TEXT = 24_000


def browser():
    places = [os.environ.get(v, "") for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    for app in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for place in places:
            if place and (Path(place) / app).exists():
                return str(Path(place) / app)
    for name in ("msedge", "chrome", "google-chrome", "chromium"):
        if shutil.which(name):
            return shutil.which(name)
    raise RuntimeError("Edge or Chrome wasn't found on this PC")


def check(address):
    """Public websites only: never this PC, the router or anything else at home."""
    if "://" not in address:
        address = "https://" + address
    parts = urlsplit(address)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("that isn't a website address")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except OSError:
        raise ValueError(f"{parts.hostname} couldn't be found") from None
    if not all(ipaddress.ip_address(f[4][0].split("%")[0]).is_global for f in found):
        raise ValueError("that address isn't a public website")
    return address


class Words(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "head"}
    LINES = {"p", "div", "li", "br", "tr", "section", "article", "header", "footer", "nav",
             "button", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "main"}

    def __init__(self, address):
        super().__init__()
        self.address, self.skipping, self.out, self.links = address, [], [], {}
        self.title, self.in_title = "", False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.in_title = tag == "title"
        if tag in self.SKIP:
            self.skipping.append(tag)
        if tag in self.LINES:
            self.out.append("\n")
        if tag == "a" and (attrs.get("href") or "").startswith(("http", "/", "#/")):
            self.links[urljoin(self.address, attrs["href"])] = len(self.out)
        if tag == "img" and attrs.get("alt") and not self.skipping:
            self.out.append(f" [picture: {attrs['alt']}] ")

    def handle_endtag(self, tag):
        self.in_title = False
        if tag in self.skipping:
            while self.skipping and self.skipping.pop() != tag:
                pass
        if tag in self.LINES:
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_title and not self.title:
            self.title = data.strip()
        if not self.skipping:
            self.out.append(data)


def to_text(html, address):
    words = Words(address)
    words.feed(html)
    text = re.sub(r"[^\S\n]+", " ", "".join(words.out))
    text = re.sub(r"\s*\n\s*", "\n", text).strip()
    return words.title, text, list(words.links)[:40]


def run(address, *what, seconds=45):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as blank:
        out = subprocess.run(
            [browser(), "--headless=new", "--disable-gpu", "--no-first-run",
             "--no-default-browser-check", "--disable-extensions", "--disable-sync",
             "--mute-audio", "--hide-scrollbars", f"--user-data-dir={blank}",
             "--window-size=1280,2400", "--virtual-time-budget=12000", *what, address],
            capture_output=True, timeout=seconds, creationflags=NO_WINDOW,
            env={k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")})
    return out.stdout.decode("utf-8", "replace")


def read(address):
    """Return (words for Claude, picture or None)."""
    address = check(address)
    title, text, links = to_text(run(address, "--dump-dom"), address)
    picture = None
    if len(text) < 80:  # drawn rather than written: take a picture of it instead
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            shot = Path(folder) / "page.png"
            run(address, f"--screenshot={shot}")
            if shot.exists() and shot.stat().st_size < 3_500_000:
                picture = shot.read_bytes()
    if not text and not picture:
        raise RuntimeError("the page came up empty")
    if len(text) > MOST_TEXT:
        text = text[:MOST_TEXT] + "\n(The rest was left out.)"
    words = (f"Here is {address} as a signed-out visitor's browser shows it.\n"
             f"Title: {title}\n\n{text}")
    if links:
        words += "\n\nLinks on the page:\n" + "\n".join(links)
    return words, picture
