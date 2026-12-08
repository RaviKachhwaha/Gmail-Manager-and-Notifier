import config_manager


def disable_startup():
    if config_manager.set_windows_startup(False):
        config_manager.save_config({"start_with_windows": False})
        print("Gmail Assistant auto-start has been disabled.")
    else:
        print("Could not update Windows startup settings.")


if __name__ == "__main__":
    disable_startup()
