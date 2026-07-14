"""
downloader.py — Abstracción de yt-dlp para descarga de audio desde YouTube.
"""

import os
import yt_dlp


def download_audio(url: str, output_dir: str, progress_callback=None) -> str:
    """
    Descarga el audio de un video de YouTube en formato m4a/mp3.

    Args:
        url: URL del video de YouTube.
        output_dir: Directorio donde se guardará el archivo de audio.
        progress_callback: Función opcional que recibe un dict con info de progreso.

    Returns:
        Ruta absoluta del archivo de audio descargado.

    Raises:
        Exception: Si la descarga falla.
    """
    os.makedirs(output_dir, exist_ok=True)
    output_template = os.path.join(output_dir, "%(id)s.%(ext)s")

    def _hook(d):
        if progress_callback:
            progress_callback(d)

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [_hook],
        "postprocessors": [],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_id = info["id"]
        ext = info.get("ext", "m4a")
        audio_path = os.path.join(output_dir, f"{video_id}.{ext}")

    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"No se encontró el archivo de audio descargado: {audio_path}")

    return audio_path
