"""Runs F.R.I.D.A.Y for your phone on your own private Vercel account.

Your PC never uses this file. A small private website checks that it's you, then
passes your phone's requests here together with a secret key. Nothing without the
key gets an answer.
"""
import os
import secrets
import shutil
import threading

import friday
import phone

PORT = 8080


class Handler(phone.Handler):
    key = ""

    def host_ok(self):
        return bool(self.key) and secrets.compare_digest(
            (self.headers.get("X-Friday-Key") or "").encode(), self.key.encode())

    def end_headers(self):
        self.send_header("X-Friday", "1")  # so the website knows it reached her
        super().end_headers()

    def origin_ok(self):
        return True  # the website in front has checked it already

    def paired(self):
        return True


class Link(phone.PhoneLink):
    handler = Handler
    address = "0.0.0.0"


def settings():
    cfg = friday.load_config()
    cfg.update(place="cloud", see_screen=False, web_search=True, voice_engine="")
    return cfg


def main():
    Handler.key = os.environ.pop("FRIDAY_KEY")  # gone before Claude or a browser starts
    cfg = settings()
    about = os.environ.pop("FRIDAY_ABOUT", "")
    if about:
        (friday.HERE / "about_me.txt").write_text(about, encoding="utf-8")
    screen = friday.Screen()
    ears = phone_ears(cfg)
    brain = friday.Brain(cfg, shutil.which("claude"))
    brain.memory.keep_watch()
    Link(cfg, brain, ears, friday.Voice(cfg), screen, port=PORT)
    print("ready", flush=True)
    threading.Event().wait()


def phone_ears(cfg):
    """Only the part that understands speech: there's no microphone here."""
    ears = object.__new__(friday.Ears)
    ears.load(cfg)
    return ears


if __name__ == "__main__":
    main()
