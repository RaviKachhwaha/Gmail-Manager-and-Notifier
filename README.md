# Gmail Assistant

This is a Windows tray app and desktop Gmail Manager. It runs quietly in your taskbar tray (`M` icon), watches your Primary inbox for unread mail, sends 3-stage reminders, and lets you read, reply, preview attachments, and draft emails with AI and voice, to give a new expraince of mail system and without any add's like shown in Gmail website.

## What it does

- **Tray monitoring & 3-stage alerts**: It will check Gmail in the background in (30s default) and fires a toast when mail arrives, a second reminder after 10 min, and a third reminder after more 5 min later that reads a short summary of that email aloud using Edge TTS.
- **Desktop Gmail Manager**: I also have Browse Primary, Promotions, Social, Updates, Starred, Sent, Drafts, All Mail, Spam, Trash, and your custom Gmail labels. Search mail, mark read/unread, star, archive, apply/move labels, or delete.
- **HTML viewer, zoom & previews**: This is a best thing in this it will renders formatted HTML mail with inline images, auto-fits wide emails (`Fit`, `+`, `-`), scrolls smoothly with the mouse wheel in every pane, and opens image/text/file attachments directly without forcing downloads first.
- **Local cache**: I allways saves loaded emails, labels, and inline images under `%APPDATA%\GmailAssistant\cache\` so folders open right away and only fetch new mail on sync.
- **Compose & AI tools**: It have new mail send system with To, CC, BCC, attachments, contacts (`contacts.csv`), and Drafts. Includes AI email drafting and email summaries.
- **Themes & Settings**: It includes Classic Navy, Warm Orange, Slate Dark, Midnight Orange, Emerald Light, and Royal Indigo themes with slim scrollbars. Settings auto-save to `%APPDATA%\GmailAssistant\config.json`, where saved Gmail and App Password fields can be viewed (`Show`) or updated anytime.

## Install on Windows

First download the `GmailAssistant-Setup-v1.0.0.exe` from Releases and run it. See [INSTALL.md](INSTALL.md) for App Password steps and controls.

## Run from Source

It requires Windows 10/11 and Python 3.10+:

```powershell
git clone https://github.com/YOUR_USERNAME/Gmail-Manager.git
cd Gmail-Manager
pip install -r requirements.txt
pythonw app.py
```

Project folder main layout: `app.py` (tray & monitor loop), `core/` (IMAP/SMTP, SQLite cache, HTML formatter, AI, TTS, alerts, config), `ui/` (Gmail Manager, Settings, themes), `cli/` (terminal helpers), and `assets/`.

## Sharing / Building a Clean Copy of it

If anyone need to share it or make a more best copy of it, first do these things.

- **Remove credentials before sharing**: First make a copy of the project folder and run `python clean_credentials.py` inside the copy (add `--dry-run` to preview first). It resets saved credentials in source files to placeholders and deletes local contacts, logs, `.db` caches, `build/`, `dist/`, and temp audio files.
- **Build the installer**: Next run the `python build_release.py --version 1.0.0` (needs `pyinstaller`). It outputs a credential-scrubbed `dist/GmailAssistant-Setup-v1.0.0.exe` and `dist/INSTALL.md`. Pass `--clean-dir <path>` to export clean source directly, or `--upload --repo owner/name --tag v1.0.0` with `GITHUB_TOKEN` set to publish to GitHub Releases.
