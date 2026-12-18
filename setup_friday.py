"""One-time setup. Explains each package and asks before installing it."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = HERE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

PACKAGES = [
    ("faster-whisper", "LISTENING: turns your speech into text on this PC.", True),
    ("sounddevice", "MIC AND SPEAKERS: records from your mic and plays sound.", True),
    ("piper-tts", "VOICE: speaks the answers on this PC. If you skip it, or it "
                  "fails,\n  F.R.I.D.A.Y. uses the built-in Windows voice.", False),
]

VOICES = [
    ("en_GB-jenny_dioco-medium", "Jenny, Irish (your pick)"),
    ("en_GB-alba-medium", "Alba, Scottish"),
    ("en_GB-cori-medium", "Cori, British"),
    ("en_US-amy-medium", "Amy, American"),
]


def yes(question):
    return input(f"{question} (y/n) ").strip().lower() in ("y", "yes")


def python(*args, **kwargs):
    return subprocess.run([str(PYTHON), *args], **kwargs).returncode == 0


def installed(package):
    return python("-m", "pip", "show", "-q", package,
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install_packages():
    if not PYTHON.exists():
        print("Making a private Python space inside this folder (.venv)...")
        subprocess.run([sys.executable, "-m", "venv", str(HERE / ".venv")], check=True)
    for name, why, required in PACKAGES:
        print(f"\n{name}\n  {why}")
        if installed(name):
            print("  Already installed.")
            continue
        if not yes("  Install it, plus the helper packages it needs, from pip?"):
            if required:
                sys.exit(f"F.R.I.D.A.Y. can't work without {name}. Nothing more was installed.")
            continue
        # Ready-made packages only: nothing gets compiled or run during install.
        if not python("-m", "pip", "install", "--only-binary", ":all:", name):
            if required:
                sys.exit(f"\n{name} didn't install. Send Claude the message above.")
            print("  Piper didn't install, so F.R.I.D.A.Y. will use the Windows voice.")


def download_whisper(model):
    print(f"\nSPEECH MODEL: '{model}', about 150 MB, downloaded once from Hugging Face.")
    if not yes("  Download it?"):
        sys.exit("F.R.I.D.A.Y. can't hear you without it.")
    code = ("import sys; from faster_whisper import WhisperModel; "
            "WhisperModel(sys.argv[1], device='cpu', compute_type='int8', "
            "download_root=sys.argv[2])")
    env = dict(os.environ, HF_HUB_DISABLE_TELEMETRY="1",
               HF_HUB_DISABLE_SYMLINKS_WARNING="1")
    if not python("-c", code, model, str(HERE / "models"), env=env):
        sys.exit("\nThe speech model didn't download. Check the internet and run setup again.")


def get_voice(name):
    folder = HERE / "voices"
    folder.mkdir(exist_ok=True)
    if (folder / f"{name}.onnx").exists() and (folder / f"{name}.onnx.json").exists():
        return True
    return python("-m", "piper.download_voices", name, cwd=folder)


def pick_voice(cfg):
    if not installed("piper-tts"):
        return
    print("\nVOICES: about 60 MB each, downloaded once from Hugging Face.")
    choices = VOICES if yes("  Hear all four? (n = just use Jenny)") else VOICES[:1]
    ready = [(name, label) for name, label in choices if get_voice(name)]
    if not ready:
        print("  No voice downloaded, so F.R.I.D.A.Y. will use the Windows voice.")
        return
    if len(ready) == 1:
        cfg["voice"] = ready[0][0]
        return
    sample = ("import sys, friday; "
              "friday.Voice(friday.load_config(), sys.argv[1])"
              ".say('Good day, boss. Friday here. All systems are up and running.')")
    while True:
        for number, (name, label) in enumerate(ready, 1):
            print(f"  {number}. {label}")
            python("-c", sample, name, cwd=HERE)
        answer = input("  Type the number you like, or r to hear them again: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(ready):
            cfg["voice"] = ready[int(answer) - 1][0]
            return


def main():
    if sys.version_info < (3, 10) or sys.maxsize < 2**32:
        sys.exit("F.R.I.D.A.Y. needs 64-bit Python 3.10 or newer. See README.md, step 1.")
    print("F.R.I.D.A.Y. SETUP\nEverything goes inside this folder. You'll be asked before each step.")
    if not shutil.which("claude"):
        print("\nNote: Claude Code wasn't found. You'll need it before F.R.I.D.A.Y. can answer.")
    config_file = HERE / "config.json"
    cfg = json.loads(config_file.read_text(encoding="utf-8-sig"))
    install_packages()
    download_whisper(cfg["whisper_model"])
    pick_voice(cfg)
    config_file.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print("\nInstalled. Now let's make sure she hears you and talks back.\n")
    sys.exit(0 if python("friday.py", "--check", cwd=HERE) else 1)


if __name__ == "__main__":
    main()
