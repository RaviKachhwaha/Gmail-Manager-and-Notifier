import argparse
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent

USER_RE = re.compile(r'^(\s*GMAIL_USER\s*=\s*)(["\']).*?\2', re.MULTILINE)
PASS_RE = re.compile(r'^(\s*GMAIL_PASS\s*=\s*)(["\']).*?\2', re.MULTILINE)
GH_TOKEN_RE = re.compile(r"\b(?:ghp_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")

SENSITIVE_FILES = {
    "contacts.csv",
    ".env",
    "credentials.json",
    "token.json",
    "config.json",
    "config.tmp",
    "test_launch_output.txt",
}
CLEAN_EXTS = {".log", ".mp3", ".wav", ".tmp", ".db", ".sqlite", ".spec"}
CLEAN_DIRS = {"generated_media", "build", "dist", "__pycache__", "cache"}
SKIP_WALK_DIRS = {".git", ".venv", "venv", "env"}


def scrub_text(content: str) -> tuple[str, bool]:
    updated = USER_RE.sub(lambda m: f'{m.group(1)}"your_email@gmail.com"', content)
    updated = PASS_RE.sub(lambda m: f'{m.group(1)}"xxxx xxxx xxxx xxxx"', updated)
    updated = GH_TOKEN_RE.sub("YOUR_GITHUB_TOKEN", updated)
    return updated, updated != content


def clean_project_dir(target_root: Path, dry_run: bool = False) -> tuple[list[str], list[str]]:
    scrubbed_files: list[str] = []
    removed_items: list[str] = []

    for dirpath, dirnames, filenames in os.walk(target_root, topdown=True):
        cur = Path(dirpath)
        dirnames[:] = [d for d in dirnames if d not in SKIP_WALK_DIRS]

        for dname in list(dirnames):
            if dname in CLEAN_DIRS:
                dpath = cur / dname
                rel = str(dpath.relative_to(target_root))
                if not dry_run:
                    shutil.rmtree(dpath, ignore_errors=True)
                removed_items.append(rel + "/")
                dirnames.remove(dname)

        for fname in filenames:
            fpath = cur / fname
            rel = str(fpath.relative_to(target_root))
            if fname in SENSITIVE_FILES or fpath.suffix.lower() in CLEAN_EXTS:
                if not dry_run:
                    try:
                        fpath.unlink()
                    except OSError:
                        pass
                removed_items.append(rel)
                continue

            if fpath.suffix.lower() in {".py", ".pyw", ".md", ".txt", ".json", ".bat", ".ps1"}:
                try:
                    raw = fpath.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                new_text, changed = scrub_text(raw)
                if changed:
                    if not dry_run:
                        fpath.write_text(new_text, encoding="utf-8")
                    scrubbed_files.append(rel)

    return scrubbed_files, removed_items


def clean_appdata(dry_run: bool = False) -> str | None:
    appdata = os.getenv("APPDATA")
    if not appdata:
        return None
    data_dir = Path(appdata) / "GmailAssistant"
    if not data_dir.exists():
        return None
    if not dry_run:
        shutil.rmtree(data_dir, ignore_errors=True)
    return str(data_dir)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Remove credentials, personal files, logs, and build artifacts from this project copy."
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files")
    parser.add_argument(
        "--also-appdata",
        action="store_true",
        help="Also delete saved runtime config/cache under %APPDATA%\\GmailAssistant",
    )
    args = parser.parse_args()

    mode = "[DRY RUN] " if args.dry_run else ""
    print(f"{mode}Cleaning project copy at: {ROOT}")

    scrubbed, removed = clean_project_dir(ROOT, dry_run=args.dry_run)
    for rel in scrubbed:
        print(f"  Scrubbed credentials: {rel}")
    for rel in removed:
        print(f"  Removed:              {rel}")

    if args.also_appdata:
        wiped = clean_appdata(dry_run=args.dry_run)
        if wiped:
            print(f"  Removed AppData:      {wiped}")

    if not scrubbed and not removed:
        print("  Already clean - no credentials or temporary files found.")
    else:
        print(f"Done. Scrubbed {len(scrubbed)} file(s), removed {len(removed)} item(s).")


if __name__ == "__main__":
    main()
