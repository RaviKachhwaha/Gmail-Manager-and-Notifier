import os
from winotify import Notification, audio
from core import app_config


def _resolve_icon() -> str:
    gif_path = app_config.get_resource_path(os.path.join("assets", "alert_animation.gif"))
    if os.path.exists(gif_path):
        return gif_path
    png_path = app_config.get_resource_path(os.path.join("assets", "app_icon.png"))
    if os.path.exists(png_path):
        return png_path
    return ""


def show_alert(text: str, title: str, url_show: str = "", url_detail: str = "") -> None:
    icon_path = _resolve_icon()
    kwargs = {
        "app_id": "Gmail Assistant",
        "title": title,
        "msg": text,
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
