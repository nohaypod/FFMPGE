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
    """Retorna la duración en segundos del video.

    Usa el contenedor (format) como fuente primaria porque es más fiable
    que la duración del stream individual, especialmente en archivos con
    audio opus en MP4 u otros contenedores mixtos.
    """
    data = _probe_video(video_path)
    # Fuente 1: duración del contenedor (más confiable)
    container_dur = data.get("format", {}).get("duration")
    if container_dur is not None:
        return float(container_dur)
    # Fuente 2: duración del stream de video
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and "duration" in stream:
            return float(stream["duration"])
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


def _get_audio_channels(audio_path: str) -> int:
    """Retorna el número de canales del primer stream de audio del archivo."""
    data = _probe_video(audio_path)
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "audio":
            return int(stream.get("channels", 2))
    return 2  # asumir estéreo por defecto


def _has_audio_stream(video_path: str) -> bool:
    """Retorna True si el archivo tiene al menos un stream de audio."""
    try:
        data = _probe_video(video_path)
        return any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    except Exception:
        return False


def add_audio_layers(
    video_path: str,
    output_path: str,
    sfx_layers: list[dict] | None = None,
    background_music: dict | None = None,
    keep_original_audio: bool = True,
    original_audio_volume: float = 1.0,
    progress_callback=None,
) -> str:
    """
    Mezcla múltiples capas de audio sobre un video existente sin re-codificar el stream de video.

    Args:
        video_path: Ruta al video base (MP4/MOV/AVI/MKV…).
        output_path: Ruta del archivo MP4 de salida.
        sfx_layers: Lista de efectos de sonido. Cada elemento es un dict con:
            - "path" (str): Ruta al archivo de audio del SFX.
            - "start" (str | float): Tiempo de inicio como segundos o "MM:SS"/"HH:MM:SS".
            - "volume" (float): Volumen del SFX entre 0.0 y 1.0 (default 1.0).
        background_music: Configuración de música de fondo. Dict con:
            - "path" (str): Ruta al archivo de audio.
            - "volume" (float): Volumen entre 0.0 y 1.0 (default 1.0).
            - "fade_in" (float): Duración del fade-in en segundos (default 0).
            - "fade_out" (float): Duración del fade-out en segundos (default 0).
            - "loop" (bool): Si True, repite la música hasta llenar el video (default True).
        keep_original_audio: Si True, conserva el audio original del video.
        original_audio_volume: Volumen del audio original entre 0.0 y 1.0 (default 1.0).
        progress_callback: Función opcional que recibe líneas de log de FFmpeg.

    Returns:
        Ruta del video generado.

    Raises:
        ValueError: Si no se especifica ninguna capa de audio activa.
    """
    sfx_layers = sfx_layers or []

    if not keep_original_audio and not background_music and not sfx_layers:
        raise ValueError(
            "Debe especificarse al menos una capa de audio activa "
            "(audio original, música de fondo o efectos de sonido)."
        )

    ffmpeg = _ffmpeg_path()
    video_duration = get_video_duration(video_path)

    # ── Construcción de inputs ────────────────────────────────────────────────
    cmd = [ffmpeg, "-y"]
    cmd += ["-i", video_path]  # [0] siempre el video base

    input_idx = 1
    sfx_indices = []
    for sfx in sfx_layers:
        cmd += ["-i", sfx["path"]]
        sfx_indices.append(input_idx)
        input_idx += 1

    bg_idx = None
    if background_music:
        bg_start = background_music.get("start", 0)
        if isinstance(bg_start, str) and bg_start:
            bg_start_secs = time_to_seconds(bg_start) if ":" in str(bg_start) else float(bg_start)
        else:
            bg_start_secs = float(bg_start or 0)
        seek_args = ["-ss", str(bg_start_secs)] if bg_start_secs > 0 else []
        if background_music.get("loop", True):
            cmd += seek_args + ["-stream_loop", "-1", "-i", background_music["path"]]
        else:
            cmd += seek_args + ["-i", background_music["path"]]
        bg_idx = input_idx
        input_idx += 1

    # ── Construcción del filter_complex ──────────────────────────────────────
    filter_parts = []
    mix_inputs = []

    # Audio original del video (solo si el video tiene pista de audio)
    if keep_original_audio and _has_audio_stream(video_path):
        filter_parts.append(f"[0:a]volume={original_audio_volume:.3f}[orig_a]")
        mix_inputs.append("[orig_a]")

    # Efectos de sonido posicionados en su timestamp
    for i, (sfx, idx) in enumerate(zip(sfx_layers, sfx_indices)):
        start = sfx.get("start", 0)
        if isinstance(start, str):
            start = time_to_seconds(start) if ":" in start else float(start or "0")
        start_ms = int(float(start) * 1000)
        vol = float(sfx.get("volume", 1.0))
        channels = _get_audio_channels(sfx["path"])

        label = f"[sfx{i}]"
        # Convertir mono a estéreo antes de adelay (adelay asume estéreo)
        if channels == 1:
            chain = f"[{idx}:a]pan=stereo|c0=c0|c1=c0,adelay={start_ms}|{start_ms},volume={vol:.3f}{label}"
        else:
            chain = f"[{idx}:a]adelay={start_ms}|{start_ms},volume={vol:.3f}{label}"
        filter_parts.append(chain)
        mix_inputs.append(label)

    # Música de fondo: recortar a la duración del video + fades opcionales
    if background_music and bg_idx is not None:
        vol = float(background_music.get("volume", 1.0))
        fade_in = float(background_music.get("fade_in", 0))
        fade_out = float(background_music.get("fade_out", 0))

        chain = f"[{bg_idx}:a]atrim=duration={video_duration:.3f}"
        if fade_in > 0:
            chain += f",afade=t=in:st=0:d={fade_in:.3f}"
        if fade_out > 0:
            fade_out_start = max(0.0, video_duration - fade_out)
            chain += f",afade=t=out:st={fade_out_start:.3f}:d={fade_out:.3f}"
        chain += f",volume={vol:.3f}[bg_a]"
        filter_parts.append(chain)
        mix_inputs.append("[bg_a]")

    # Mezcla final — normalize=0 para preservar los volúmenes individuales
    # duration=longest: la mezcla dura hasta que el input más largo termine,
    # evitando que un stream con metadatos cortos (ej. opus en MP4) corte todo.
    n = len(mix_inputs)
    if n == 1:
        filter_complex = ";".join(filter_parts)
        aout_label = mix_inputs[0]
    else:
        mix_filter = (
            f"{''.join(mix_inputs)}amix=inputs={n}:duration=longest:normalize=0[aout]"
        )
        filter_parts.append(mix_filter)
        filter_complex = ";".join(filter_parts)
        aout_label = "[aout]"

    # ── Comando final: -c:v copy para no re-codificar el video ───────────────
    # -t video_duration garantiza que el output tiene exactamente la duración
    # del video original, sin importar cuánto duren los inputs de audio.
    cmd += [
        "-filter_complex", filter_complex,
        "-map", "0:v:0",
        "-map", aout_label,
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(video_duration),
        output_path,
    ]

    _run_ffmpeg(cmd, progress_callback)
    return output_path


def extract_thumbnail(video_path: str, output_path: str, timestamp: float = 1.0) -> str:
    """Extrae un frame del video como imagen JPEG.

    Args:
        video_path: Ruta al video.
        output_path: Ruta donde guardar el JPEG.
        timestamp: Segundo en el que capturar el frame (default 1.0).

    Returns:
        Ruta del JPEG generado.
    """
    ffmpeg = _ffmpeg_path()
    cmd = [
        ffmpeg, "-y",
        "-ss", str(max(0.0, timestamp)),
        "-i", video_path,
        "-vframes", "1",
        "-q:v", "2",
        output_path,
    ]
    subprocess.run(cmd, capture_output=True)
    if not os.path.isfile(output_path):
        raise RuntimeError(f"No se pudo extraer el frame de: {video_path}")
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
