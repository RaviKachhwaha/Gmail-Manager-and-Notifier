import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import app_config


def main():
    parser = argparse.ArgumentParser(description="Enable or disable Windows startup for Gmail Assistant.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--enable", action="store_true", help="Enable auto-start at Windows login")
    group.add_argument("--disable", action="store_true", help="Disable auto-start at Windows login")
    args = parser.parse_args()

    enabled = bool(args.enable)
    if app_config.set_windows_startup(enabled):
        app_config.save_config({"start_with_windows": enabled})
        print(f"Windows auto-start {'enabled' if enabled else 'disabled'}.")
    else:
        print("Could not update Windows startup setting.")


if __name__ == "__main__":
    main()
