import config_manager


def add_to_startup():
    if config_manager.set_windows_startup(True):
        config_manager.save_config({"start_with_windows": True})
        print("Added Gmail Assistant to Windows startup.")
    else:
        print("Failed to add Gmail Assistant to Windows startup.")


if __name__ == "__main__":
    add_to_startup()
