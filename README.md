# Gmail AI Assistant

A lightweight Windows background app that watches your Gmail Primary inbox, pops up native toast alerts using your custom GIF animation when unread mail arrives, sits quietly in your Windows taskbar tray with an M icon, and reads out AI summaries or full details when clicked.

## What it does

- Runs silently in the background with a permanent **M** icon in the Windows taskbar notification area (next to Wi-Fi/volume).
- Click the taskbar tray icon anytime to open the Settings window and edit your Gmail, App Password, voice, intervals, or Windows startup toggle.
- Polls your Gmail Primary inbox (`category:primary`) over IMAP every 30 seconds.
- Shows a Windows 10/11 toast notification with **Summarize (Voice)** and **Details (Voice)** buttons.
- Clicking a button triggers GPT-4o (`g4f`) and reads the response aloud via Edge TTS (with Windows built-in speech as a fallback).
- Sends follow-up reminders at 10 min and 20 min (+ voice reminder) if an email stays unread, and stops as soon as you read it or click a button.
- Includes `Gmail.py` for quick CLI emails using a `contacts.csv` list.

## Installing from Releases (Recommended)

Grab `GmailAssistant-Setup-v1.0.0.exe` from the Releases page and run it. All defaults are preset in the setup window, and you can adjust everything later by clicking the **M** icon in your taskbar tray.

See [INSTALL.md](INSTALL.md) for the full install walkthrough.

## Running from source

Requires Windows 10/11 and Python 3.10+.

```powershell
git clone https://github.com/YOUR_USERNAME/Gmail-Manager.git
cd Gmail-Manager
pip install -r requirements.txt
```

Run the app (starts in the taskbar tray):

```powershell
# With console
python main_service.py

# Without console window
pythonw main_service.py
```

On first run, click the **M** icon in the taskbar tray (or wait for the setup window to pop up automatically) and enter your Gmail address and 16-character Google App Password.

## Building the `.exe` installer

You need `pyinstaller` installed (`pip install pyinstaller`). Then run:

```powershell
python build_release.py --version 1.0.0
```

This creates:
- `dist/GmailAssistant-Setup-v1.0.0.exe` (stripped, LZMA-compressed Windows installer with preset defaults and zero embedded credentials)
- `dist/INSTALL.md`

Optional flags:
- `--clean-dir ..\Gmail-Assistant-Clean` exports an unzipped credential-free copy of the source repo ready to push to GitHub.
- `--upload --repo owner/name --tag v1.0.0` (with `GITHUB_TOKEN` set) creates the GitHub Release and uploads `GmailAssistant-Setup-v1.0.0.exe`, `INSTALL.md`, and `build_release.py`.

## Troubleshooting

- **Login fails**: make sure you used a 16-character Google App Password (with 2-Step Verification on) and enabled IMAP in Gmail settings.
- **Tray icon hidden**: Windows sometimes tucks new tray icons under the `^` arrow next to Wi-Fi/clock. Drag it onto the taskbar to keep it visible.
- **No toast notification**: check that Windows Do Not Disturb / Focus Assist is turned off.
