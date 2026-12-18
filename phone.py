"""Lets your phone talk to F.R.I.D.A.Y on this PC.

The phone page is only served to this PC itself (127.0.0.1). Tailscale, a private
link between your own devices, carries it to your phone over HTTPS. A phone also has
to be paired once with a code shown in her window.
"""
import base64
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

import phone_page

HERE = Path(__file__).resolve().parent
PORT = 47614
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MOST_SOUND = 16000 * 2 * 40  # 40 seconds
MOST_PICTURE = 4_000_000     # a photo, as text


class Pairing:
    """One code at a time, good for five minutes, five tries and one phone."""

    def __init__(self, path=None):
        self.path = path or HERE / "phones.json"
        self.lock = threading.Lock()
        self.code, self.ends, self.tries = None, 0.0, 0
        try:
            self.phones = set(json.loads(self.path.read_text()))
        except (OSError, ValueError):
            self.phones = set()

    @staticmethod
    def mark(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def save(self):
        self.path.write_text(json.dumps(sorted(self.phones)))

    def new_code(self):
        with self.lock:
            self.code = f"{secrets.randbelow(1_000_000):06d}"
            self.ends, self.tries = time.monotonic() + 300, 0
            return self.code

    def pair(self, code):
        """Return a long secret for the phone to keep, or None."""
        with self.lock:
            if not self.code or time.monotonic() > self.ends:
                return None
            self.tries += 1
            good = secrets.compare_digest(str(code).encode(), self.code.encode())
            if good or self.tries >= 5:
                self.code = None
            if not good:
                return None
            token = secrets.token_urlsafe(32)
            self.phones.add(self.mark(token))
            self.save()
            return token

    def knows(self, token):
        return bool(token) and self.mark(token) in self.phones

    def forget_all(self):
        with self.lock:
            self.phones.clear()
            self.code = None
            self.save()


def to_wav(rate, audio):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Friday"
    sys_version = ""
    timeout = 60
    link = None  # set by PhoneLink

    def log_message(self, *_):
        pass  # nothing about your questions is logged

    def reply(self, status, body=b"", kind="application/json", **headers):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def host_ok(self):
        """Only her own private address, so no other website can reach her."""
        host = (self.headers.get("Host") or "").lower()
        name = host.rsplit(":", 1)[0]
        return name in ("127.0.0.1", "localhost") or name.endswith(".ts.net")

    def origin_ok(self):
        origin = self.headers.get("Origin") or ""
        return urlsplit(origin).netloc == self.headers.get("Host", "")

    def paired(self):
        found = re.search(r"(?:^|;\s*)friday=([\w-]+)", self.headers.get("Cookie") or "")
        return bool(found) and self.link.pairing.knows(found[1])

    def do_GET(self):
        if not self.host_ok():
            return self.reply(403)
        path = urlsplit(self.path).path
        if path == "/hello":
            return self.reply(200, {"paired": self.paired(), **self.link.about()})
        if path in phone_page.FILES:
            kind, body = phone_page.FILES[path]
            return self.reply(200, body() if callable(body) else body, kind)
        return self.reply(404)

    def do_POST(self):
        self.close_connection = True  # a refused body is never read as a new request
        if (not self.host_ok() or not self.origin_ok()
                or self.headers.get("X-Friday") != "1"):
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.reply(400)
        where = urlsplit(self.path)
        if not 0 <= size <= (MOST_PICTURE if where.path == "/ask" else MOST_SOUND):
            return self.reply(413)
        if where.path != "/pair" and not self.paired():
            return self.reply(401)
        body = self.rfile.read(size)
        try:
            if where.path == "/hear":
                mode = parse_qs(where.query).get("mode", ["wake"])[0]
                return self.reply(200, self.link.hear(body, mode))
            data = json.loads(body or b"{}")
            if where.path == "/pair":
                token = self.link.pairing.pair(data.get("code", ""))
                if not token:
                    return self.reply(403, {"error": "That code didn't work."})
                return self.reply(200, {"ok": True}, Set_Cookie=(
                    f"friday={token}; Path=/; Max-Age=31536000; HttpOnly; Secure; SameSite=Strict"))
            if where.path == "/ask":
                return self.reply(200, self.link.ask(str(data.get("text", ""))[:4000],
                                                     bool(data.get("followup")),
                                                     base64.b64decode(data.get("picture") or "",
                                                                      validate=True),
                                                     str(data.get("kind", ""))))
            if where.path == "/say":
                sound = self.link.say(str(data.get("text", ""))[:900])
                return self.reply(200, sound, "audio/wav") if sound else self.reply(204)
        except (ValueError, AttributeError, struct.error):
            return self.reply(400)
        except Exception as error:
            return self.reply(500, {"error": str(error)[:300]})
        return self.reply(404)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows that would let others share the port


class PhoneLink:
    handler = Handler
    address = "127.0.0.1"

    def __init__(self, cfg, brain, ears, voice, screen, port=PORT, pairing=None):
        import friday
        self.friday = friday
        self.cfg, self.brain, self.ears = cfg, brain, ears
        self.voice, self.screen = voice, screen
        self.pairing = pairing or Pairing()
        self.pattern = friday.wake_pattern(cfg["wake_words"])
        handler = type("PhoneHandler", (self.handler,), {"link": self})
        for attempt in range(20):  # the old version may still be closing
            try:
                self.server = Server((self.address, port), handler)
                break
            except OSError:
                if attempt == 19:
                    raise
                time.sleep(0.5)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def about(self):
        return {"name": self.cfg["name"], "wake": self.cfg["wake_words"][0].title(),
                "boss": self.cfg["call_me"], "wait": self.cfg["reply_seconds"] or 10,
                "chat": self.cfg["reply_seconds"] > 0, "pause": self.cfg["pause_seconds"],
                "sensitivity": self.cfg["mic_sensitivity"], "version": self.friday.version(),
                "fillers": self.friday.COMMON}

    def hear(self, sound, mode):
        audio = np.frombuffer(sound[:len(sound) // 2 * 2], "<i2").astype(np.float32) / 32768
        if len(audio) < 1600:
            return {"command": None}
        loudest = float(np.percentile(np.abs(audio), 99.5))
        if loudest > 0:  # a phone's mic can be very quiet
            audio = np.clip(audio * min(30.0, 0.5 / loudest), -1, 1) if loudest < 0.5 else audio
        text = self.ears.transcribe(audio)
        called = self.friday.command_after_wake(text, self.pattern)
        command = called if mode == "wake" else (called or text)
        if command is None:
            return {"command": None}  # not for her: dropped
        return {"command": command,
                "done": bool(self.friday.DONE.match(command) or self.friday.QUIT.match(command)),
                "unfinished": bool(command and self.friday.UNFINISHED.search(command))}

    def ask(self, text, followup, photo=b"", kind=""):
        if not text.strip():
            raise ValueError("nothing to ask")
        if photo and photo[:2] != b"\xff\xd8":
            raise ValueError("not a photo")
        if self.friday.FORGET.match(text):
            self.brain.session = None
            answer = "Done. Clean slate."
        else:
            quiet = self.friday.Screen()  # don't change what the PC's window is showing
            quiet.window = self.screen.window
            cfg, photos = self.cfg, [photo] if photo else []
            if photo:  # the question is about the photo, not the PC's screen
                cfg = {**cfg, "see_screen": False}

            def ask(words, **more):
                picture = more.get("picture")
                if photos and not picture:
                    picture = photos.pop()
                    if kind == "screen":
                        words = ("(The picture is the user's phone screen, taken as they called "
                                 f"you.) {words}")
                return self.brain.ask(words, followup=followup, picture=picture)

            wants = []
            if cfg["place"] == "cloud" and not photo:  # she may ask for the camera
                plain = ask

                def ask(words, **more):
                    said = plain(words, **more)
                    if said.strip().lower() == "[look]":
                        wants.append(True)
                    return said

            answer = self.friday.answer_question(self.brain, cfg, quiet, text, ask)
            if wants:
                return {"look": True}
        if answer is None:
            return {"ignored": True}
        self.screen.heard(text)
        self.screen.answered(self.cfg["name"], answer)
        spoken = self.friday.speakable(answer, self.cfg["name"])
        problem = getattr(self.brain, "problem", "")
        if isinstance(problem, str) and problem:  # show the reason, but don't read it out
            answer = f"{answer} ({problem})"
        return {"answer": self.friday.speakable(answer), "pieces": self.friday.phrases(spoken)}

    def say(self, text):
        text = self.friday.speakable(text, self.cfg["name"])
        return self.voice.as_wav(text) if text else None


# ----------------------------------------------------------------- Tailscale

def tailscale():
    for name in ("ProgramFiles", "ProgramFiles(x86)"):
        path = Path(os.environ.get(name, "")) / "Tailscale" / "tailscale.exe"
        if os.environ.get(name) and path.exists():
            return str(path)
    return shutil.which("tailscale")


def call(*args, seconds=20):
    try:
        out = subprocess.run([tailscale(), *args], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=seconds,
                             stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        return out.returncode, out.stdout + out.stderr
    except subprocess.TimeoutExpired as late:  # it waits while asking you to allow something
        parts = [p.decode("utf-8", "replace") if isinstance(p, bytes) else p or ""
                 for p in (late.stdout, late.stderr)]
        return 1, "".join(parts)


def connect():
    """Return (state, detail): missing, signed_out, allow, problem or ready."""
    if not tailscale():
        return "missing", "https://tailscale.com/download"
    code, out = call("status", "--json")
    try:
        status = json.loads(out)
    except ValueError:
        return "signed_out", ""
    if status.get("BackendState") != "Running":
        return "signed_out", ""
    code, out = call("serve", "--bg", "--https=443", str(PORT))
    if code:
        page = re.search(r"https://login\.tailscale\.com/\S+", out)
        return ("allow", page[0]) if page else ("problem", out.strip()[:300])
    name = (status.get("Self") or {}).get("DNSName", "").rstrip(".")
    return ("ready", f"https://{name}") if name else ("problem", "Tailscale gave no address.")


def disconnect():
    if tailscale():
        call("serve", "--https=443", "off")
