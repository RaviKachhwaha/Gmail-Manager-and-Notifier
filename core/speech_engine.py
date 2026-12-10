import asyncio
import ctypes
import logging
import os
import subprocess
import tempfile
import threading
import uuid
import edge_tts
from core import app_config

DEFAULT_VOICE = "en-IN-PrabhatNeural"
log = logging.getLogger("GmailAssistant")
_SPEECH_LOCK = threading.Lock()

_FEMALE_HINTS = ("neerja", "sonia", "aria", "jenny", "natasha", "clara", "emily")


def _play_mp3_winmm(file_path: str) -> None:
    winmm = ctypes.windll.winmm
    alias = f"ga_{uuid.uuid4().hex[:8]}"
    buf = ctypes.create_unicode_buffer(256)

    err = winmm.mciSendStringW(f'open "{file_path}" type mpegvideo alias {alias}', buf, 256, 0)
    if err != 0:
        raise RuntimeError(f"winmm open failed with code {err}")
    try:
        winmm.mciSendStringW(f"play {alias} wait", buf, 256, 0)
    finally:
        winmm.mciSendStringW(f"close {alias}", buf, 256, 0)


def _play_mp3(file_path: str) -> None:
    _play_mp3_winmm(file_path)


def _speak_sapi_fallback(text: str, voice_hint: str = "") -> None:
    clean = text.replace('"', "'").replace("\r", " ").replace("\n", " ")
    hint_lower = voice_hint.lower()
    gender = "Female" if any(name in hint_lower for name in _FEMALE_HINTS) else "Male"
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"try {{ $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::{gender}) }} catch {{}}; "
        f'$s.Speak("{clean}")'
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        creationflags=flags,
        check=False,
    )


async def _generate_speech(text: str, output_path: str, voice: str) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)


def speak(text: str, voice: str | None = None) -> None:
    if not text or not text.strip():
        return

    if voice is not None and voice.strip():
        selected_voice = voice.strip()
    else:
        cfg = app_config.load_config()
        selected_voice = str(cfg.get("voice") or DEFAULT_VOICE).strip()

    with _SPEECH_LOCK:
        fd, temp_path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)
        try:
            log.info(f"[VoiceTTS] Speaking via {selected_voice}")
            asyncio.run(_generate_speech(text, temp_path, selected_voice))
            _play_mp3(temp_path)
        except Exception as e:
            log.warning(f"[VoiceTTS] Edge TTS error with '{selected_voice}' ({e}), trying fallback.")
            try:
                _speak_sapi_fallback(text, selected_voice)
            except Exception as e2:
                log.error(f"[VoiceTTS] Fallback error: {e2}")
        finally:
            try:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            except OSError:
                pass
