# Installation Guide

Follow these steps to install Gmail Assistant on Windows using the `.exe` installer from GitHub Releases.

## 1. Download and run the installer

Download `GmailAssistant-Setup-v1.0.0.exe` from the Releases page and double-click it.
If Windows SmartScreen shows a warning ("Windows protected your PC"), click **More info** -> **Run anyway** (the installer is unsigned because it's an open-source build).

## 2. Review preset options in the install window

Everything comes preset out of the box (install folder, 30-second check interval, 10-minute reminder interval, Edge voice, and Windows auto-start).

You can either:
- Enter your **Gmail Address** and **16-character App Password** right inside the install window, OR
- Leave them blank, finish the install, and fill them in anytime later from the taskbar tray icon.

Click **Install Now**.

## 3. Get a Gmail App Password (if you haven't yet)

Google blocks regular Gmail passwords for IMAP scripts, so you need an App Password:

1. Go to your Google Account -> **Security**.
2. Make sure **2-Step Verification** is turned on.
3. Search for **App passwords** at the top and create one for Mail / Windows.
4. Copy the 16-character code.
5. In Gmail on the web, open **Settings -> See all settings -> Forwarding and POP/IMAP**, select **Enable IMAP**, and save changes.

## 4. Changing settings later from the taskbar

Once installed and running, look for the **M icon** in the Windows taskbar notification area (bottom-right, next to Wi-Fi and volume; check the `^` overflow arrow if Windows hides new icons).

- **Click the M icon** to open the Settings window and change your Gmail, App Password, voice, check intervals, or Windows auto-start.
- **Right-click the M icon** to quickly check your inbox, pause/resume monitoring, open the log file, or exit.
- Closing the Settings window leaves the app running quietly in the tray.

## 5. Uninstalling

You can uninstall anytime from **Windows Settings -> Apps -> Installed apps -> Gmail Assistant**, or via **Uninstall Gmail Assistant** in the Start Menu.
