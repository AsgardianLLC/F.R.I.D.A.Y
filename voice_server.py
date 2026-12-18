"""Runs the natural voice in its own process, inside its own .voice folder.

friday.py sends one JSON line per phrase. This answers with one JSON line and then
the sound itself. It stops by itself when F.R.I.D.A.Y. closes.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["HF_HOME"] = str(HERE / "voice_model")
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
# After setup, never go online.
os.environ["HF_HUB_OFFLINE"] = "0" if "--download" in sys.argv else "1"

# Keep the real output for sound only. Anything a library prints goes elsewhere.
OUT = os.fdopen(os.dup(1), "wb")
os.dup2(2, 1)


def send(info, sound=b""):
    OUT.write(json.dumps({**info, "bytes": len(sound)}).encode() + b"\n" + sound)
    OUT.flush()


def main():
    try:
        import numpy as np
        from kittenml import KittenTTS
        try:
            import torch
            torch.set_num_threads(max(2, (os.cpu_count() or 4) - 2))
        except Exception:
            pass
        model = KittenTTS("KittenML/kitten-tts-2")
        rate = int(model.sample_rate)
    except Exception as error:
        send({"error": f"{type(error).__name__}: {error}"})
        return 1
    send({"ready": True, "rate": rate})
    for line in sys.stdin.buffer:
        ask = json.loads(line)
        try:
            began = time.monotonic()
            extra = {"preset": ask["preset"]} if ask.get("preset") else {}
            audio = np.asarray(model.generate(ask["text"], voice=ask["voice"], **extra))
            if audio.dtype.kind == "i":
                audio = audio / 32768
            audio = np.clip(audio.squeeze(), -1, 1).astype(np.float32)
            send({"id": ask["id"], "took": time.monotonic() - began}, audio.tobytes())
        except Exception as error:
            send({"id": ask["id"], "error": f"{type(error).__name__}: {error}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
