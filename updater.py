"""The UPDATE button: finds a newer F.R.I.D.A.Y., checks it, and installs it.

It looks in the GitHub project named in config.json, then in the Downloads folder
for a newer FRIDAY zip. It only looks when the button is clicked.
"""
import io
import json
import re
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEEP = {"config.json", "about_me.txt"}  # yours: never replaced
SAFE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.(?:py|bat|md|json|txt)|\.gitignore")
LIMIT = 5_000_000
HOME_PAGE = "AsgardianLLC/F.R.I.D.A.Y"  # where new versions are published


def current(folder=HERE):
    try:
        return int((folder / "version.txt").read_text().strip())
    except (OSError, ValueError):
        return 0


def read_zip(data):
    """Return {file name: contents}, refusing anything that isn't a plain small app file."""
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > LIMIT:
            raise ValueError("The update is far bigger than it should be.")
        for item in z.infolist():
            parts = item.filename.split("/")
            if item.is_dir() or len(parts) != 2 or parts[0] in ("", ".", ".."):
                continue  # everything she needs sits directly in one folder
            if SAFE_NAME.fullmatch(parts[1]):
                files[parts[1]] = z.read(item)
    for needed in ("friday.py", "friday_app.py", "updater.py", "version.txt", "config.json"):
        if needed not in files:
            raise ValueError(f"The update is missing {needed}.")
    for name, data in files.items():
        if name.endswith(".py"):
            compile(data, name, "exec")  # a damaged download stops here
    json.loads(files["config.json"])
    return files


def download(url):
    with urllib.request.urlopen(url, timeout=20) as page:
        data = page.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("The update is far bigger than it should be.")
    return data


def from_github(project):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", project or ""):
        return None
    try:
        version = download(f"https://raw.githubusercontent.com/{project}/main/version.txt")
        if int(version) <= current():
            return None
        return read_zip(download(f"https://codeload.github.com/{project}/zip/refs/heads/main"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None  # not set up yet
        raise


def from_downloads(folder=None):
    folder = folder or Path.home() / "Downloads"
    best = None
    for path in folder.glob("FRIDAY*.zip"):
        try:
            files = read_zip(path.read_bytes())
            version = int(files["version.txt"])
        except (OSError, ValueError, SyntaxError, zipfile.BadZipFile):
            continue
        if version > current() and (best is None or version > best[0]):
            best = (version, files)
    return best[1] if best else None


def find(cfg):
    """Return (version, where it came from, files), or None if she's up to date."""
    trouble = None
    files = None
    try:
        for project in dict.fromkeys((HOME_PAGE, cfg.get("update_from"))):
            files = files or from_github(project)
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile) as error:
        trouble = error
    if files:
        return int(files["version.txt"]), "GITHUB", files
    files = from_downloads()
    if files:
        return int(files["version.txt"]), "DOWNLOADS", files
    if trouble:
        raise RuntimeError(f"Couldn't check for updates: {trouble}")
    return None


def install(files, folder=HERE):
    """Swap in the new files. The old ones are kept in the 'previous' folder."""
    backup = folder / "previous"
    shutil.rmtree(backup, ignore_errors=True)
    backup.mkdir()
    for name in {*files, "config.json"}:
        if (folder / name).exists():
            shutil.copy2(folder / name, backup / name)
    try:
        for name, data in files.items():
            if name not in KEEP or not (folder / name).exists():
                (folder / name).write_bytes(data)
        # Add any new settings, and keep every choice already made.
        path = folder / "config.json"
        cfg = json.loads(files["config.json"])
        cfg.update(json.loads(path.read_text(encoding="utf-8-sig")))
        path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    except Exception:
        for saved in backup.iterdir():
            shutil.copy2(saved, folder / saved.name)
        raise
