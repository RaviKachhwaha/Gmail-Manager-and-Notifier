import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SOURCE_FILES = [
    "app.py",
    "installer_gui.py",
    "build_release.py",
    "clean_credentials.py",
    "requirements.txt",
    "contacts.csv.example",
    "README.md",
    "INSTALL.md",
    ".gitignore",
    "core/__init__.py",
    "core/app_config.py",
    "core/gmail_client.py",
    "core/mail_cache.py",
    "core/mail_formatter.py",
    "core/ai_assistant.py",
    "core/speech_engine.py",
    "core/notifications.py",
    "ui/__init__.py",
    "ui/theme.py",
    "ui/mail_window.py",
    "ui/settings_window.py",
    "cli/__init__.py",
    "cli/send_mail.py",
    "cli/startup_toggle.py",
]

# Heavy packages installed in global Python that the app does not use
APP_EXCLUDES = [
    "pygame",
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "tensorboard",
    "keras",
    "transformers",
    "accelerate",
    "datasets",
    "tokenizers",
    "safetensors",
    "ultralytics",
    "cv2",
    "scipy",
    "numpy",
    "pandas",
    "matplotlib",
    "seaborn",
    "plotly",
    "altair",
    "bokeh",
    "vtk",
    "vtkmodules",
    "trimesh",
    "build123d",
    "cadquery_ocp_novtk",
    "chromadb",
    "onnxruntime",
    "playwright",
    "selenium",
    "nodriver",
    "zendriver",
    "undetected_chromedriver",
    "curl_cffi",
    "fastapi",
    "uvicorn",
    "starlette",
    "gradio",
    "streamlit",
    "flask",
    "django",
    "werkzeug",
    "IPython",
    "jupyter",
    "notebook",
    "pytest",
    "black",
    "ruff",
    "mypy",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "wx",
    "boto3",
    "botocore",
    "openai",
    "anthropic",
    "whisper",
    "whisperx",
    "TTS",
    "vosk",
    "pyarrow",
    "h5py",
    "lxml",
    "PIL.ImageQt",
    "unittest",
    "pydoc",
    "doctest",
    "lib2to3",
]

# Installer only uses stdlib + tkinter
INSTALLER_EXCLUDES = APP_EXCLUDES + [
    "PIL",
    "PIL.ImageTk",
    "tkinterweb",
    "tkinterweb_tkhtml",
    "pystray",
    "winotify",
    "imap_tools",
    "g4f",
    "edge_tts",
    "aiohttp",
    "requests",
    "certifi",
    "urllib3",
    "charset_normalizer",
    "idna",
    "pydantic",
    "cryptography",
    "sqlite3",
    "ssl",
    "email.test",
]

USER_RE = re.compile(r'^(\s*GMAIL_USER\s*=\s*)(["\']).*?\2', re.MULTILINE)
PASS_RE = re.compile(r'^(\s*GMAIL_PASS\s*=\s*)(["\']).*?\2', re.MULTILINE)


def scrub_credentials(text):
    text = USER_RE.sub(lambda m: f'{m.group(1)}"your_email@gmail.com"', text)
    text = PASS_RE.sub(lambda m: f'{m.group(1)}"xxxx xxxx xxxx xxxx"', text)
    return text


def read_clean_bytes(src_path):
    if src_path.suffix in {".py", ".pyw"}:
        return scrub_credentials(src_path.read_text(encoding="utf-8")).encode("utf-8")
    return src_path.read_bytes()


def export_clean_repo(target_dir):
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    files = list(SOURCE_FILES)
    assets_dir = ROOT / "assets"
    if assets_dir.exists():
        for asset in assets_dir.rglob("*"):
            if asset.is_file():
                files.append(str(asset.relative_to(ROOT)).replace("\\", "/"))

    for rel in files:
        src = ROOT / rel
        if not src.exists():
            continue
        dst = target_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(read_clean_bytes(src))
    return target_dir


def _prune_tcl_tk(app_dir):
    internal = app_dir / "_internal"
    if not internal.exists():
        return
    for root_name in ("tcl", "tk", "_tcl_data", "_tk_data"):
        for sub in ("tzdata", "msgs", "demos", "images"):
            p = internal / root_name / sub
            if p.exists():
                shutil.rmtree(p, ignore_errors=True)


def _ensure_build_python(custom_python=None):
    if custom_python:
        return str(custom_python)

    venv_dir = ROOT / "build" / ".venv"
    venv_py = venv_dir / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)

    print("[0/3] Setting up isolated minimal build venv...")
    venv_dir.parent.mkdir(parents=True, exist_ok=True)
    pkgs = [
        "imap-tools>=1.5.0",
        "g4f>=0.3.0",
        "winotify>=1.1.0",
        "edge-tts>=6.1.0",
        "pystray>=0.19.0",
        "pillow>=10.0.0",
        "tkinterweb>=4.0.0",
        "pyinstaller>=6.0.0",
    ]
    uv_check = subprocess.run([sys.executable, "-m", "uv", "--version"], capture_output=True)
    if uv_check.returncode == 0:
        subprocess.run([sys.executable, "-m", "uv", "venv", str(venv_dir), "--python", sys.executable], check=True)
        subprocess.run([sys.executable, "-m", "uv", "pip", "install", "--python", str(venv_py), *pkgs], check=True)
    else:
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
        subprocess.run([str(venv_py), "-m", "pip", "install", "--disable-pip-version-check", *pkgs], check=True)
    return str(venv_py)


def _run_pyinstaller(build_py, cmd_args, cwd):
    cmd = [build_py, "-m", "PyInstaller"] + cmd_args
    proc = subprocess.run(cmd, cwd=str(cwd), check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"PyInstaller failed with exit code {proc.returncode}")


def build_installer_exe(version, out_dir, build_py=None):
    build_py = _ensure_build_python(build_py)
    build_dir = ROOT / "build"
    stage_dir = build_dir / "stage"
    app_dist = build_dir / "app_dist"
    app_work = build_dir / "app_work"
    setup_work = build_dir / "setup_work"

    for d in (stage_dir, app_dist, app_work, setup_work):
        if d.exists():
            shutil.rmtree(d)

    out_dir.mkdir(parents=True, exist_ok=True)

    # Ensure icon and animation assets exist
    if not (ROOT / "assets" / "app_icon.ico").exists() or not (ROOT / "assets" / "app_icon.png").exists():
        raise FileNotFoundError("Missing assets/app_icon.ico or assets/app_icon.png")

    # Stage clean credential-free source before compiling
    export_clean_repo(stage_dir)

    print("[1/3] Building GmailAssistant.exe (stripped onedir)...")
    app_args = [
        "--onedir",
        "--noconsole",
        "--noconfirm",
        "--clean",
        "--name", "GmailAssistant",
        "--icon", str(stage_dir / "assets" / "app_icon.ico"),
        "--distpath", str(app_dist),
        "--workpath", str(app_work),
        "--specpath", str(build_dir),
        "--add-data", f"{stage_dir / 'assets'};assets",
        "--hidden-import", "pystray._win32",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "PIL.ImageTk",
        "--hidden-import", "tkinterweb",
        "--collect-all", "tkinterweb_tkhtml",
        "--hidden-import", "g4f.client",
    ]
    for mod in APP_EXCLUDES:
        app_args.extend(["--exclude-module", mod])
    app_args.append(str(stage_dir / "app.py"))
    _run_pyinstaller(build_py, app_args, stage_dir)

    built_app_dir = app_dist / "GmailAssistant"
    _prune_tcl_tk(built_app_dir)

    print("[2/3] Compressing payload with LZMA...")
    payload_path = build_dir / "payload.lzma"
    if payload_path.exists():
        payload_path.unlink()

    with zipfile.ZipFile(payload_path, "w", compression=zipfile.ZIP_LZMA, compresslevel=9) as zf:
        for file_path in built_app_dir.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, file_path.relative_to(built_app_dir))

    print("[3/3] Building GmailAssistant-Setup.exe...")
    setup_name = f"GmailAssistant-Setup-v{version}"
    setup_args = [
        "--onefile",
        "--noconsole",
        "--noconfirm",
        "--clean",
        "--name", setup_name,
        "--icon", str(stage_dir / "assets" / "app_icon.ico"),
        "--distpath", str(out_dir),
        "--workpath", str(setup_work),
        "--specpath", str(build_dir),
        "--add-data", f"{payload_path};.",
        "--add-data", f"{stage_dir / 'assets' / 'app_icon.png'};assets",
        "--add-data", f"{stage_dir / 'assets' / 'app_icon.ico'};assets",
    ]
    for mod in INSTALLER_EXCLUDES:
        setup_args.extend(["--exclude-module", mod])
    setup_args.append(str(stage_dir / "installer_gui.py"))
    _run_pyinstaller(build_py, setup_args, stage_dir)

    shutil.copy2(ROOT / "INSTALL.md", out_dir / "INSTALL.md")
    exe_path = out_dir / f"{setup_name}.exe"
    return exe_path


def github_request(url, token, data=None, headers=None, method="GET"):
    req_headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "gmail-assistant-release-script",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else {}


def get_or_create_release(repo, tag, token, notes):
    api_base = f"https://api.github.com/repos/{repo}/releases"
    try:
        return github_request(f"{api_base}/tags/{tag}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise

    payload = json.dumps({
        "tag_name": tag,
        "name": f"Gmail Assistant {tag}",
        "body": notes,
        "draft": False,
        "prerelease": False,
    }).encode("utf-8")
    return github_request(
        api_base,
        token,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )


def upload_asset(upload_url_template, file_path, token):
    upload_base = upload_url_template.split("{")[0]
    target_url = f"{upload_base}?name={file_path.name}"
    content_type = "application/octet-stream"
    data = file_path.read_bytes()

    try:
        return github_request(
            target_url,
            token,
            data=data,
            headers={"Content-Type": content_type},
            method="POST",
        )
    except urllib.error.HTTPError as e:
        if e.code == 422:
            raise RuntimeError(
                f"Asset '{file_path.name}' already exists on this release. Delete it on GitHub or bump the version."
            ) from e
        raise


def main():
    parser = argparse.ArgumentParser(
        description="Build the Windows .exe installer package and install guide for GitHub Releases."
    )
    parser.add_argument("--version", default="1.0.0", help="Release version (default: 1.0.0)")
    parser.add_argument("--out", default="dist", help="Output directory (default: dist)")
    parser.add_argument("--clean-dir", default=None, help="Export a clean credential-free repo folder")
    parser.add_argument("--upload", action="store_true", help="Upload installer .exe, script, and guide to GitHub Releases")
    parser.add_argument("--repo", help="GitHub repo in owner/name format (required with --upload)")
    parser.add_argument("--tag", help="Release tag, e.g. v1.0.0 (defaults to v<version>)")
    parser.add_argument("--token", help="GitHub token (or set GITHUB_TOKEN env var)")

    args = parser.parse_args()
    out_dir = (ROOT / args.out).resolve()

    exe_path = build_installer_exe(args.version, out_dir)
    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"Installer EXE: {exe_path} ({size_mb:.2f} MB)")
    print(f"Install guide: {out_dir / 'INSTALL.md'}")

    if args.clean_dir:
        clean_path = export_clean_repo((ROOT / args.clean_dir).resolve())
        print(f"Clean repo:    {clean_path}")

    if args.upload:
        token = args.token or os.getenv("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Error: pass --token or set GITHUB_TOKEN before using --upload.")
        if not args.repo:
            raise SystemExit("Error: pass --repo owner/name when using --upload.")

        tag = args.tag or f"v{args.version}"
        notes = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        release = get_or_create_release(args.repo, tag, token, notes)
        upload_url = release["upload_url"]

        for asset in [exe_path, out_dir / "INSTALL.md", ROOT / "build_release.py"]:
            upload_asset(upload_url, asset, token)
            print(f"Uploaded:      {asset.name}")

        print(f"Release URL:   {release.get('html_url')}")


if __name__ == "__main__":
    main()
