"""Puts together what was said, so it can be read and copied.

Claude Code already keeps her conversations on this PC. This only reads them; it
makes no extra copy and sends nothing anywhere.
"""
import datetime
import json
import os
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAMP = re.compile(r"^\[\w+, \w+ \d\d, \d{4}, \d\d:\d\d [AP]M\](?: \(follow-up\))?\n")
PAGE = re.compile(r"^.*\n\nNow answer what I asked: ", re.S)
SIGNALS = re.compile(r"^\s*\[(?:look|ignore|open\s+\S+)\]\s*$", re.I)


def words(message):
    content = message.get("content")
    if isinstance(content, str):
        return content
    return "\n".join(part.get("text", "") for part in content or []
                     if isinstance(part, dict) and part.get("type") == "text")


def read_file(path, since):
    """One saved conversation, as (time, "YOU" or "HER", words)."""
    mine = str(HERE / "brain").lower()
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
            kind = entry.get("type")
            if (kind not in ("user", "assistant") or entry.get("isSidechain")
                    or entry.get("isMeta") or entry.get("isApiErrorMessage")):
                continue
            if str(entry.get("cwd", "")).lower() != mine:
                return []
            when = datetime.datetime.fromisoformat(
                entry["timestamp"].replace("Z", "+00:00")).timestamp()
            text = words(entry["message"]).replace("\r\n", "\n").strip()  # Windows line ends
        except (ValueError, KeyError, AttributeError, TypeError):
            continue
        if when < since or not text:
            continue
        if kind == "user":
            if not STAMP.match(text):
                continue  # something a tool sent back, not you
            asked = STAMP.sub("", text)
            text = PAGE.sub("", asked).removeprefix("Here's my screen. ").strip()
            if text != asked.strip():  # the same question again, with a page or picture
                while out and out[-1][1] == "HER" and len(out) > 1 and out[-2][2] == text:
                    out.pop()
                if out and out[-1][1:] == ("YOU", text):
                    continue
            out.append((when, "YOU", text))
        elif SIGNALS.match(text):
            if "[ignore]" in text.lower() and out and out[-1][1] == "YOU":
                out.pop()  # it wasn't meant for her
        elif out and out[-1][1] == "HER":
            out[-1] = (when, "HER", text)  # keep the answer, not "let me check"
        elif out:
            out.append((when, "HER", text))
    return out


def history(hours=24):
    since = time.time() - hours * 3600
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    said = []
    for path in (home / "projects").glob("*brain*/*.jsonl"):
        try:
            if path.stat().st_mtime >= since:
                said += read_file(path, since)
        except OSError:
            continue
    return sorted(said, key=lambda entry: entry[0])


def combine(saved, talked):
    """Saved conversations, plus anything from this session that isn't in them yet."""
    known = {re.sub(r"\W+", "", text).lower() for _, _, text in saved}
    extra = [(when, "YOU" if who == "YOU" else "HER", text) for when, who, text in talked
             if re.sub(r"\W+", "", text).lower() not in known]
    return sorted([*saved, *extra], key=lambda entry: entry[0])


def as_text(entries, name):
    out, day = [], None
    for when, who, text in entries:
        moment = datetime.datetime.fromtimestamp(when)
        if moment.date() != day:
            day = moment.date()
            out.append(moment.strftime("%A, %B %d, %Y"))
        clock = moment.strftime("%I:%M %p").lstrip("0")
        out.append(f"{'ME' if who == 'YOU' else name} ({clock}):\n{text}")
    return "\n\n".join(out)
