"""Installs the natural Irish voice. Asks first, and changes nothing until it works."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOM = HERE / ".voice"
PYTHON = ROOM / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
LINE = ("Good day, boss. I've been through everything, and honestly, it's looking good. "
        "There's just one thing I'd want you to see before you head out.")


def yes(question):
    return input(f"{question} (y/n) ").strip().lower() in ("y", "yes")


def pip(*args):
    return subprocess.run([str(PYTHON), "-m", "pip", "install", *args]).returncode == 0


def install():
    if not PYTHON.exists():
        print("\nMaking a separate space for it (.voice)...")
        subprocess.run([sys.executable, "-m", "venv", str(ROOM)], check=True)
    print("\nInstalling. This is the long part, so let it run...\n")
    if pip("--only-binary", ":all:", "kittenml"):
        return True
    print("\nOne of its helper packages has no ready-made version, so it would have to")
    print("be put together on this PC. That means running that package's own setup code.")
    return yes("  Go ahead with that?") and pip("kittenml")


def tell_friday(message):
    try:
        with socket.create_connection(("127.0.0.1", 47613), timeout=1) as s:
            s.sendall(message)
            return s.recv(2) == b"ok"
    except OSError:
        return False


def restart():
    tell_friday(b"friday-stop")
    time.sleep(1)
    runner = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(runner if runner.exists() else sys.executable),
                      str(HERE / "friday_app.py"), "--updated"], cwd=HERE)


def main():
    import friday

    print("A MORE HUMAN VOICE\n")
    print("Voice:     Saoirse, an Irish woman")
    print("Package:   kittenml (KittenTTS 2), from pip, plus the helpers it needs.")
    print("           The big helper is PyTorch, which runs the voice.")
    print("Size:      a large download, about 2 GB of space in all")
    print("Cost:      free for personal use, no account, runs on this PC")
    print("Memory:    up to about 6 GB while Friday is open, so quit her before gaming")
    print("\nYour current voice stays as the backup.\n")
    if not yes("Install it?"):
        print("Nothing was changed.")
        return
    if not install():
        print("\nIt didn't install. Friday keeps her current voice.")
        print("Send Claude a picture of the message above.")
        return

    print("\nGetting the voice itself (about 1 GB, once) and loading it...")
    cfg = friday.load_config()
    cfg.update(voice_engine="kitten", voice_preset="")
    screen = friday.Screen()
    try:
        engine = friday.NaturalVoice(cfg, download=True, patience=3600)
        engine.make(friday.COMMON[0])  # the first one is always slow
        while True:
            for number, preset in enumerate(("", "expressive"), 1):
                cfg["voice_preset"] = preset
                print(f"\n  {number}. {'Expressive' if preset else 'Steady'}")
                sound, took = engine.make(LINE)
                seconds = len(sound) / engine.rate
                print(f"     Made {seconds:.1f} seconds of speech in {took:.1f} seconds.")
                friday.play([(engine.rate, sound)], cfg, screen)
            answer = input("\n  Type 1 or 2 to choose, r to hear them again, "
                           "or n to keep the old voice: ").strip().lower()
            if answer == "n":
                engine.close()
                print("  Keeping the voice you had.")
                return
            if answer in ("1", "2"):
                cfg["voice_preset"] = "" if answer == "1" else "expressive"
                break
        if took > seconds * 1.5:
            print("\nThis PC makes speech slower than she talks, so long answers will take")
            print("a while to start.")
            if not yes("  Use it anyway?"):
                engine.close()
                return
        print("\nGetting her everyday lines ready...")
        for text in friday.common_lines(cfg):
            engine.make(text, keep=True)
        engine.close()
    except Exception as error:
        print(f"\nThe new voice didn't work: {error}")
        print("Friday keeps her current voice. Send Claude a picture of this.")
        return

    path = HERE / "config.json"
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print("\nDone. Restarting Friday with her new voice.")
    restart()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Friday keeps her current voice.")
    input("\nPress Enter to close this window.")
