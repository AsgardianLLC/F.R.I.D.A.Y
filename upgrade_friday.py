"""Installs or updates F.R.I.D.A.Y in C:\\FRIDAY, reusing the downloads you have."""
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

NEW = Path(__file__).resolve().parent
HOME = Path(os.environ.get("FRIDAY_HOME", r"C:\FRIDAY"))
FILES = ["friday.py", "friday_app.py", "setup_friday.py", "upgrade_friday.py",
         "updater.py", "version.txt", "eyes.py", "pages.py", "transcript.py", "light.py", "phone.py", "phone_page.py", "cloud.py", "voice_server.py", "new_voice.py", "new_voice.bat",
         "test_friday.py", "setup.bat", "start_friday.bat", "upgrade.bat",
         "README.md", ".gitignore"]
DOWNLOADS = [".venv", "models", "voices"]


def yes(question):
    return input(f"{question} (y/n) ").strip().lower() in ("y", "yes")


def complete(folder):
    return (folder / "friday.py").exists() and all((folder / d).is_dir() for d in DOWNLOADS[:2])


def find_old():
    """Look in the usual places for the first version's folder."""
    user = Path.home()
    places = [NEW, user / "OneDrive" / "Desktop", user / "Desktop", user / "Downloads",
              user / "OneDrive" / "Documents", user / "Documents"]
    for place in places:
        for depth in range(5):
            for found in place.glob("*/" * depth + "friday.py"):
                if complete(found.parent):
                    return found.parent
    return None


def still_running():
    """True if her window is open or hidden. Asking also brings it up."""
    try:
        with socket.create_connection(("127.0.0.1", 47613), timeout=1) as s:
            s.sendall(b"friday-show")
            return s.recv(2) == b"ok"
    except OSError:
        return False


def powershell(script, **env):
    return subprocess.run(["powershell", "-NoProfile", "-Command", script],
                          env={**os.environ, **env}).returncode == 0


def shortcut(where, arguments):
    """where is 'Desktop' or 'Startup'."""
    return powershell(
        "$f=[Environment]::GetFolderPath($env:F_WHERE);"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $f 'FRIDAY.lnk'));"
        "$s.TargetPath=$env:F_EXE;$s.Arguments=$env:F_ARGS;"
        "$s.WorkingDirectory=$env:F_HOME;$s.Save()",
        F_WHERE=where, F_EXE=str(HOME / ".venv" / "Scripts" / "pythonw.exe"),
        F_ARGS=f'"{HOME / "friday_app.py"}" {arguments}'.strip(), F_HOME=str(HOME))


def main():
    print("F.R.I.D.A.Y UPDATE\n")
    print("This gives her a window, and lets her listen in the background.")
    print("It installs no new packages.\n")
    old = HOME if complete(HOME) else find_old()
    if not old:
        sys.exit("I couldn't find the first version. Tell Claude, and leave this open.")
    update = (HOME / "friday_app.py").exists()  # her window is already installed
    question = (f"Update her in {HOME} and keep your settings?" if update else
                f"Put her in {HOME}, copying the downloads from\n  {old} ?")
    if not yes(question):
        sys.exit("Nothing was changed.")

    while still_running():
        input("  She's still running. Click QUIT in her window, wait a few seconds,\n"
              "  then press Enter here.")

    HOME.mkdir(exist_ok=True)
    if old != HOME:
        for name in DOWNLOADS:
            if (old / name).is_dir():
                print(f"  Copying {name}...")
                shutil.copytree(old / name, HOME / name, dirs_exist_ok=True)
    if NEW != HOME:
        for name in FILES:
            shutil.copy2(NEW / name, HOME / name)

    if (NEW / "about_me.txt").exists() and not (HOME / "about_me.txt").exists():  # never replace notes you've edited
        shutil.copy2(NEW / "about_me.txt", HOME / "about_me.txt")

    # Keep the voice and any other settings already chosen.
    cfg = json.loads((NEW / "config.json").read_text(encoding="utf-8-sig"))
    saved = {}
    if (old / "config.json").exists():
        saved = json.loads((old / "config.json").read_text(encoding="utf-8-sig"))
    cfg.update(saved)

    if cfg.get("claude_model") == "sonnet" and "thinking" not in saved:
        cfg["claude_model"] = "opus"  # the old default wasn't smart enough
    if cfg.get("suit_effect") == 0.2 and cfg.get("speech_speed") == 1.05:
        cfg.update(suit_effect=0.0, speech_speed=1.0)  # old defaults sounded robotic

    python = HOME / ".venv" / "Scripts" / "python.exe"
    test = subprocess.run([str(python), "-c", "import tkinter, sounddevice, faster_whisper"])
    if test.returncode:
        sys.exit("\nThe copy didn't work. Send Claude the message above.")

    if not update:
        print("\nWEB SEARCH: lets her search for weather, news and so on, and open websites.")
        cfg["web_search"] = yes("  Turn it on?")

        print("\nSTART WITH WINDOWS: she'll be listening whenever you're signed in to this PC.")
        if yes("  Turn it on?") and not shortcut("Startup", "--hidden"):
            print("  That didn't work. She'll still run from the desktop icon.")
        if not shortcut("Desktop", ""):
            print("  I couldn't make a desktop icon. Use start_friday in C:\\FRIDAY instead.")
    (HOME / "config.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")

    print("\nDone. Starting her now. Her window takes a few seconds to appear.")
    subprocess.Popen([str(python.with_name("pythonw.exe")), str(HOME / "friday_app.py"), "--updated"],
                     cwd=HOME)
    if old != HOME:
        print(f"\nOnce you're happy with her, you can delete the old folder:\n  {old}")


if __name__ == "__main__":
    main()
