import os
from winotify import Notification, audio
import config_manager


def _resolve_icon():
    gif_path = config_manager.get_resource_path("animation_For_Alert2.gif")
    if os.path.exists(gif_path):
        return gif_path
    logo_png = config_manager.get_resource_path(os.path.join("assets", "logo.png"))
    if os.path.exists(logo_png):
        return logo_png
    return ""


def Alert(Text, title, url_show="", url_detail=""):
    icon_path = _resolve_icon()
    kwargs = {
        "app_id": "Gmail Assistant",
        "title": title,
        "msg": Text,
        "duration": "short",
    }
    if icon_path:
        kwargs["icon"] = icon_path

    toast = Notification(**kwargs)
    toast.set_audio(audio.Default, loop=False)

    if url_show:
        toast.add_actions(label="Summarize (Voice)", launch=url_show)
    if url_detail:
        toast.add_actions(label="Details (Voice)", launch=url_detail)

    toast.show()
