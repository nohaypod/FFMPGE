"""
video_engine.py — Composición y ejecución de comandos FFmpeg.
"""

import json
import os
import subprocess
import shutil


def _ffmpeg_path() -> str:
    # Primero busca el binario local incluido en el proyecto
    local = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bin", "ffmpeg")
    if os.path.isfile(local) and os.access(local, os.X_OK):
        return local
    # Fallback: PATH del sistema
    path = shutil.which("ffmpeg")
    if not path:
        raise EnvironmentError(
            "FFmpeg no encontrado. Coloca el binario en bin/ffmpeg o agrégalo al PATH."
        )
    return path


def _ffprobe_path() -> str:
    local = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bin", "ffprobe")
    if os.path.isfile(local) and os.access(local, os.X_OK):
        return local
    path = shutil.which("ffprobe")
    if not path:
        raise EnvironmentError(
            "ffprobe no encontrado. Coloca el binario en bin/ffprobe o agrégalo al PATH."
        )
    return path


def _probe_video(video_path: str) -> dict:
    """Ejecuta ffprobe y retorna el dict completo de streams + formato."""
    ffprobe = _ffprobe_path()
    cmd = [
        ffprobe, "-v", "quiet", "-print_format", "json",
        "-show_streams", "-show_format", video_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe falló al analizar: {video_path}")
    return json.loads(result.stdout)


def get_video_duration(video_path: str) -> float:
    """Retorna la duración en segundos del video."""
    data = _probe_video(video_path)
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and "duration" in stream:
            return float(stream["duration"])
    # Fallback: duración del contenedor
    duration = data.get("format", {}).get("duration")
    if duration is not None:
        return float(duration)
    raise RuntimeError(f"No se pudo determinar la duración del video: {video_path}")


def get_video_dimensions(video_path: str) -> tuple[int, int]:
    """Retorna (width, height) del primer stream de video."""
    data = _probe_video(video_path)
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            w = stream.get("width")
            h = stream.get("height")
            if w and h:
                return int(w), int(h)
    raise RuntimeError(f"No se encontraron dimensiones de video en: {video_path}")


def time_to_seconds(time_str: str) -> float:
    """
    Convierte 'MM:SS' o 'HH:MM:SS' a segundos.
    """
    parts = time_str.strip().split(":")
    parts = [float(p) for p in parts]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    elif len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Formato de tiempo inválido: {time_str}")


def _run_ffmpeg(cmd: list, progress_callback=None) -> None:
    """Ejecuta un comando FFmpeg y envía cada línea al callback."""
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    for line in process.stdout:
        line = line.rstrip()
        if progress_callback:
            progress_callback(line)
    process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"FFmpeg terminó con código de error {process.returncode}")


def replace_audio_in_video(
    video_path: str,
    audio_path: str | None,
    output_path: str,
    audio_start: str,
    duration: int | None,
    progress_callback=None,
    mute: bool = False,
) -> str:
    """
    Reemplaza el audio de un video original conservando el stream de video intacto.

    Args:
        video_path: Ruta al video original (MP4/MOV/AVI/MKV…).
        audio_path: Ruta al audio nuevo. Puede ser None si mute=True.
        output_path: Ruta del archivo MP4 de salida.
        audio_start: Tiempo de inicio en el audio nuevo ('MM:SS').
        duration: Duración del clip de salida en segundos. None = duración del video.
        progress_callback: Función opcional que recibe líneas de log de FFmpeg.
        mute: Si True, silencia el video (pista de silencio sin reemplazo).

    Returns:
        Ruta del video generado.
    """
    ffmpeg = _ffmpeg_path()

    if mute:
        cmd = [
            ffmpeg, "-y",
            "-i", video_path,
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k",
        ]
        if duration:
            cmd += ["-t", str(duration)]
        cmd += ["-shortest", output_path]
    else:
        start_seconds = time_to_seconds(audio_start)
        cmd = [
            ffmpeg, "-y",
            "-i", video_path,
            "-ss", str(start_seconds),
            "-i", audio_path,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
        ]
        if duration:
            cmd += ["-t", str(duration)]
        cmd += ["-shortest", output_path]

    _run_ffmpeg(cmd, progress_callback)
    return output_path


def _scale_filter(w: int, h: int) -> str:
    """Filtro FFmpeg que escala preservando ratio y añade barras negras."""
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black"
    )


def render_video(
    image_path: str,
    audio_path: str | None,
    output_path: str,
    audio_start: str,
    duration: int,
    out_width: int = 1080,
    out_height: int = 1920,
    progress_callback=None,
    mute: bool = False,
) -> str:
    """
    Genera un video MP4 a partir de una imagen estática y un segmento de audio.

    Args:
        image_path: Ruta a la imagen de fondo (PNG/JPG).
        audio_path: Ruta al archivo de audio descargado. Puede ser None si mute=True.
        output_path: Ruta del archivo MP4 de salida.
        audio_start: Tiempo de inicio en el audio ('MM:SS').
        duration: Duración total del video en segundos.
        out_width: Ancho del video de salida (default 1080).
        out_height: Alto del video de salida (default 1920).
        progress_callback: Función opcional que recibe líneas de log de FFmpeg.
        mute: Si True, genera el video con pista de silencio (sin audio real).

    Returns:
        Ruta del video generado.
    """
    ffmpeg = _ffmpeg_path()
    start_seconds = time_to_seconds(audio_start)
    vf = _scale_filter(out_width, out_height)

    if mute:
        cmd = [
            ffmpeg, "-y",
            "-loop", "1", "-i", image_path,
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", str(duration),
            "-vf", vf,
            "-c:v", "libx264", "-tune", "stillimage",
            "-c:a", "aac", "-b:a", "128k",
            "-pix_fmt", "yuv420p", "-shortest",
            output_path,
        ]
    else:
        cmd = [
            ffmpeg, "-y",
            "-loop", "1", "-i", image_path,
            "-ss", str(start_seconds), "-i", audio_path,
            "-t", str(duration),
            "-vf", vf,
            "-c:v", "libx264", "-tune", "stillimage",
            "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p", "-shortest",
            output_path,
        ]

    _run_ffmpeg(cmd, progress_callback)
    return output_path


def compose_video_with_image_transitions(
    image_path: str,
    video_path: str,
    output_path: str,
    intro_duration: float,
    intro_transition: str,
    transition_duration: float,
    show_outro: bool,
    outro_duration: float,
    outro_transition: str,
    audio_path: str | None,
    audio_start: str,
    out_width: int | None = None,
    out_height: int | None = None,
    progress_callback=None,
    mute: bool = False,
) -> str:
    """
    Compone un video con imagen de intro (y opcionalmente outro) con transiciones xfade.

    Args:
        image_path: Ruta a la imagen cortinilla (PNG/JPG).
        video_path: Ruta al video principal.
        output_path: Ruta del MP4 de salida.
        intro_duration: Duración de la imagen de intro en segundos.
        intro_transition: Nombre del efecto xfade para la transición de intro.
        transition_duration: Duración de cada transición xfade en segundos.
        show_outro: Si True, agrega la misma imagen al final del video.
        outro_duration: Duración de la imagen de outro en segundos.
        outro_transition: Nombre del efecto xfade para la transición de outro.
        audio_path: Ruta al audio. Puede ser None si mute=True.
        audio_start: Tiempo de inicio en el audio ('MM:SS').
        progress_callback: Función opcional que recibe líneas de log de FFmpeg.
        mute: Si True, usa pista de silencio en lugar de audio_path.

    Returns:
        Ruta del video generado.
    """
    ffmpeg = _ffmpeg_path()
    video_duration = get_video_duration(video_path)

    # Dimensiones de salida: usa las del video original si no se especifica formato
    if out_width and out_height:
        target_w, target_h = out_width, out_height
        force_scale = True
    else:
        target_w, target_h = get_video_dimensions(video_path)
        force_scale = False

    intro_trans_offset = intro_duration - transition_duration
    outro_trans_offset = intro_duration + video_duration - 2 * transition_duration

    # ── Construcción de inputs ────────────────────────────────────────────────
    cmd = [ffmpeg, "-y"]
    cmd += ["-loop", "1", "-t", str(intro_duration), "-i", image_path]   # [0]
    cmd += ["-i", video_path]                                              # [1]
    if show_outro:
        cmd += ["-loop", "1", "-t", str(outro_duration), "-i", image_path]  # [2]

    audio_idx = 3 if show_outro else 2
    if mute:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    else:
        start_seconds = time_to_seconds(audio_start)
        cmd += ["-ss", str(start_seconds), "-i", audio_path]

    # ── Duración total de salida (para calcular el fade-out del audio) ────────
    if show_outro:
        total_out_dur = intro_duration + video_duration + outro_duration - 2 * transition_duration
    else:
        total_out_dur = intro_duration + video_duration - transition_duration

    audio_fade_out_start = max(0.0, total_out_dur - transition_duration)

    # ── filter_complex ────────────────────────────────────────────────────────
    IMG_SCALE = f"{_scale_filter(target_w, target_h)},setsar=1,fps=30"
    VID_NORM = f"{_scale_filter(target_w, target_h)},setsar=1,fps=30" if force_scale else "setsar=1,fps=30"

    # Cadena de audio: fade-in al inicio + fade-out al final de la composición
    audio_chain = (
        f"[{audio_idx}:a]"
        f"afade=t=in:st=0:d={transition_duration},"
        f"afade=t=out:st={audio_fade_out_start:.3f}:d={transition_duration}"
        f"[aout]"
    )

    if show_outro:
        filter_complex = (
            f"[0:v]{IMG_SCALE}[intro_v];"
            f"[1:v]{VID_NORM}[main_v];"
            f"[2:v]{IMG_SCALE}[outro_v];"
            f"[intro_v][main_v]xfade=transition={intro_transition}"
            f":duration={transition_duration}:offset={intro_trans_offset}[intro_main];"
            f"[intro_main][outro_v]xfade=transition={outro_transition}"
            f":duration={transition_duration}:offset={outro_trans_offset}[outv];"
            + audio_chain
        )
    else:
        filter_complex = (
            f"[0:v]{IMG_SCALE}[intro_v];"
            f"[1:v]{VID_NORM}[main_v];"
            f"[intro_v][main_v]xfade=transition={intro_transition}"
            f":duration={transition_duration}:offset={intro_trans_offset}[outv];"
            + audio_chain
        )

    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[outv]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_path,
    ]

    _run_ffmpeg(cmd, progress_callback)
    return output_path
