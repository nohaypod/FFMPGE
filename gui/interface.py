"""
interface.py — Ventana principal de AV-Merger Studio (CustomTkinter).
"""

import os
import subprocess
import threading
import datetime
import customtkinter as ctk
from tkinter import filedialog
from PIL import Image

from core.downloader import download_audio
from core.video_engine import (
    render_video,
    replace_audio_in_video,
    compose_video_with_image_transitions,
    add_audio_layers,
    get_video_duration,
    get_video_dimensions,
    extract_thumbnail,
)

# Tema visual
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

TEMP_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "temp")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "output")

_VIDEO_EXTENSIONS = "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"
_IMAGE_EXTENSIONS = "*.png *.jpg *.jpeg *.webp"
_AUDIO_EXTENSIONS = "*.mp3 *.wav *.ogg *.aac *.m4a *.flac"

OUTPUT_FORMATS = {
    "Reel / Story  9:16  (1080×1920)": (1080, 1920),
    "Portrait feed  4:5  (1080×1350)": (1080, 1350),
    "Cuadrado  1:1  (1080×1080)":      (1080, 1080),
    "Landscape  16:9  (1920×1080)":    (1920, 1080),
}

TRANSITIONS = {
    "Desvanecimiento": "fade",
    "Fundido a negro": "fadeblack",
    "Fundido a blanco": "fadewhite",
    "Disolución": "dissolve",
    "Cortinilla →": "wipeleft",
    "Cortinilla ←": "wiperight",
    "Cortinilla ↓": "wipeup",
    "Cortinilla ↑": "wipedown",
    "Deslizamiento →": "slideleft",
    "Deslizamiento ←": "slideright",
    "Apertura circular": "circleopen",
    "Cierre circular": "circleclose",
    "Zoom entrada": "zoomin",
    "Pixelado": "pixelize",
    "Barrido radial": "radial",
}


def _parse_start_secs(s) -> float:
    """Convierte 'MM:SS', 'HH:MM:SS' o número a segundos."""
    try:
        return float(s)
    except (ValueError, TypeError):
        parts = [float(p) for p in str(s).strip().split(":")]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        return parts[0] * 60 + parts[1]


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("AV-Merger Studio")
        self.geometry("680x700")
        self.resizable(False, False)
        self._media_path = ""
        self._compose_image_path = ""
        self._compose_video_path = ""
        # Estado para capas de audio
        self._sfx_rows: list[dict] = []
        self._bg_music_path = ""
        # Estado para modo Video + SFX
        self._vyt_sfx_rows: list[dict] = []
        self._build_ui()

    # ------------------------------------------------------------------ UI --

    def _build_ui(self):
        pad = {"padx": 20, "pady": 6}

        # ── Sección 1: Inputs ────────────────────────────────────────────────
        ctk.CTkLabel(self, text="1. ACTIVOS DE ENTRADA", font=("", 13, "bold")).pack(
            anchor="w", padx=20, pady=(18, 2)
        )

        # Selector de modo
        mode_frame = ctk.CTkFrame(self)
        mode_frame.pack(fill="x", **pad)

        ctk.CTkLabel(mode_frame, text="Modo:", width=70).pack(side="left", padx=(10, 4))
        self._mode_var = ctk.StringVar(value="Imagen")
        self.mode_selector = ctk.CTkSegmentedButton(
            mode_frame,
            values=["Imagen", "Video", "Video + SFX", "Video + Imagen", "Capas de Audio"],
            variable=self._mode_var,
            command=self._on_mode_change,
        )
        self.mode_selector.pack(side="left", padx=(4, 10))

        # Media (imagen o video)
        self.media_frame = ctk.CTkFrame(self)
        self.media_frame.pack(fill="x", **pad)

        self.media_label = ctk.CTkLabel(self.media_frame, text="Imagen:", width=70)
        self.media_label.pack(side="left", padx=(10, 4))
        self.media_entry = ctk.CTkEntry(self.media_frame, placeholder_text="Ruta de la imagen…")
        self.media_entry.pack(side="left", fill="x", expand=True, padx=4)
        self.media_btn = ctk.CTkButton(
            self.media_frame, text="Seleccionar", width=110, command=self._pick_media
        )
        self.media_btn.pack(side="left", padx=(4, 10))

        # URL Audio
        self.url_frame = ctk.CTkFrame(self)
        self.url_frame.pack(fill="x", **pad)

        ctk.CTkLabel(self.url_frame, text="URL Audio:", width=100).pack(side="left", padx=(10, 4))
        self.url_entry = ctk.CTkEntry(
            self.url_frame, placeholder_text="https://www.youtube.com/watch?v=…"
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(4, 4))

        self._mute_var = ctk.BooleanVar(value=False)
        self.mute_check = ctk.CTkCheckBox(
            self.url_frame,
            text="Silencio",
            variable=self._mute_var,
            command=self._on_mute_toggle,
            width=90,
        )
        self.mute_check.pack(side="left", padx=(4, 10))

        # ── Sección "Video + Imagen": activos (oculta por defecto) ──────────
        self._compose_section = ctk.CTkFrame(self)

        ctk.CTkLabel(
            self._compose_section,
            text="VIDEO + IMAGEN: ACTIVOS",
            font=("", 12, "bold"),
        ).pack(anchor="w", padx=10, pady=(8, 2))

        compose_img_frame = ctk.CTkFrame(self._compose_section)
        compose_img_frame.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(compose_img_frame, text="Imagen:", width=70).pack(side="left", padx=(10, 4))
        self.compose_img_entry = ctk.CTkEntry(
            compose_img_frame, placeholder_text="Ruta de la imagen cortinilla…"
        )
        self.compose_img_entry.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            compose_img_frame, text="Seleccionar", width=110, command=self._pick_compose_image
        ).pack(side="left", padx=(4, 10))

        compose_vid_frame = ctk.CTkFrame(self._compose_section)
        compose_vid_frame.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(compose_vid_frame, text="Video:", width=70).pack(side="left", padx=(10, 4))
        self.compose_vid_entry = ctk.CTkEntry(
            compose_vid_frame, placeholder_text="Ruta del video principal…"
        )
        self.compose_vid_entry.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            compose_vid_frame, text="Seleccionar", width=110, command=self._pick_compose_video
        ).pack(side="left", padx=(4, 10))

        self._compose_section.pack_forget()

        # ── Sección "Video + Imagen": transiciones (oculta por defecto) ─────
        self._transitions_section = ctk.CTkFrame(self)

        ctk.CTkLabel(
            self._transitions_section,
            text="CONFIGURACIÓN DE TRANSICIONES",
            font=("", 12, "bold"),
        ).pack(anchor="w", padx=10, pady=(8, 2))

        trans_row1 = ctk.CTkFrame(self._transitions_section)
        trans_row1.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(trans_row1, text="Dur. intro (seg):", width=130).pack(side="left", padx=(10, 4))
        self.intro_dur_entry = ctk.CTkEntry(trans_row1, width=55, placeholder_text="2")
        self.intro_dur_entry.insert(0, "2")
        self.intro_dur_entry.pack(side="left", padx=4)
        ctk.CTkLabel(trans_row1, text="Transición entrada:", width=140).pack(side="left", padx=(10, 4))
        self._intro_trans_var = ctk.StringVar(value="Desvanecimiento")
        self.intro_trans_menu = ctk.CTkOptionMenu(
            trans_row1,
            values=list(TRANSITIONS.keys()),
            variable=self._intro_trans_var,
            width=170,
        )
        self.intro_trans_menu.pack(side="left", padx=(4, 10))

        trans_row2 = ctk.CTkFrame(self._transitions_section)
        trans_row2.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(trans_row2, text="Dur. transición (seg):", width=160).pack(side="left", padx=(10, 4))
        self.trans_dur_entry = ctk.CTkEntry(trans_row2, width=55, placeholder_text="0.5")
        self.trans_dur_entry.insert(0, "0.5")
        self.trans_dur_entry.pack(side="left", padx=(4, 10))

        self._show_outro_var = ctk.BooleanVar(value=False)
        self.outro_check = ctk.CTkCheckBox(
            self._transitions_section,
            text="Mostrar imagen al final",
            variable=self._show_outro_var,
            command=self._on_outro_toggle,
        )
        self.outro_check.pack(anchor="w", padx=20, pady=(4, 2))

        self._outro_frame = ctk.CTkFrame(self._transitions_section)
        outro_row = ctk.CTkFrame(self._outro_frame)
        outro_row.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(outro_row, text="Transición salida:", width=140).pack(side="left", padx=(10, 4))
        self._outro_trans_var = ctk.StringVar(value="Desvanecimiento")
        self.outro_trans_menu = ctk.CTkOptionMenu(
            outro_row,
            values=list(TRANSITIONS.keys()),
            variable=self._outro_trans_var,
            width=170,
        )
        self.outro_trans_menu.pack(side="left", padx=4)
        ctk.CTkLabel(outro_row, text="Dur. outro (seg):", width=130).pack(side="left", padx=(10, 4))
        self.outro_dur_entry = ctk.CTkEntry(outro_row, width=55, placeholder_text="2")
        self.outro_dur_entry.insert(0, "2")
        self.outro_dur_entry.pack(side="left", padx=(4, 10))

        self._transitions_section.pack_forget()

        # ── Sección "Capas de Audio" (oculta por defecto) ────────────────────
        self._audio_layers_section = ctk.CTkScrollableFrame(self, height=370)
        self._build_audio_layers_section()
        self._audio_layers_section.pack_forget()

        # ── Sección "Video + SFX" (oculta por defecto) ───────────────────────
        self._vyt_sfx_section = ctk.CTkScrollableFrame(self, height=250)
        self._build_vyt_sfx_section()
        self._vyt_sfx_section.pack_forget()

        # ── Sección 2: Timeline ──────────────────────────────────────────────
        self._timeline_section_label = ctk.CTkLabel(
            self, text="2. CONFIGURACIÓN DEL TIMELINE", font=("", 13, "bold")
        )
        self._timeline_section_label.pack(anchor="w", padx=20, pady=(14, 2))

        self._timeline_frame = ctk.CTkFrame(self)
        self._timeline_frame.pack(fill="x", **pad)

        ctk.CTkLabel(self._timeline_frame, text="Inicio audio (MM:SS):", width=160).pack(
            side="left", padx=(10, 4)
        )
        self.start_entry = ctk.CTkEntry(self._timeline_frame, placeholder_text="00:00", width=90)
        self.start_entry.pack(side="left", padx=4)

        ctk.CTkLabel(self._timeline_frame, text="Duración (seg):", width=130).pack(
            side="left", padx=(16, 4)
        )
        self.duration_entry = ctk.CTkEntry(self._timeline_frame, placeholder_text="30", width=70)
        self.duration_entry.pack(side="left", padx=(4, 10))

        # Formato de salida
        self._fmt_frame = ctk.CTkFrame(self)
        self._fmt_frame.pack(fill="x", **pad)
        ctk.CTkLabel(self._fmt_frame, text="Formato salida:", width=120).pack(side="left", padx=(10, 4))
        self._fmt_var = ctk.StringVar(value=list(OUTPUT_FORMATS.keys())[0])
        ctk.CTkOptionMenu(
            self._fmt_frame,
            values=list(OUTPUT_FORMATS.keys()),
            variable=self._fmt_var,
            width=260,
        ).pack(side="left", padx=(4, 10))

        self.duration_hint = ctk.CTkLabel(
            self,
            text="Modo video: deja Duración vacía para usar la longitud original del video.",
            text_color="gray",
            font=("", 11),
        )
        self.duration_hint.pack(anchor="w", padx=20)
        self.duration_hint.pack_forget()

        # ── Barra de progreso ────────────────────────────────────────────────
        self.progress_bar = ctk.CTkProgressBar(self)
        self.progress_bar.pack(fill="x", padx=20, pady=(12, 4))
        self.progress_bar.set(0)

        self.status_label = ctk.CTkLabel(
            self, text="Listo. Configura los parámetros y pulsa Generar.", text_color="gray"
        )
        self.status_label.pack(anchor="w", padx=20)

        # ── Sección 3: Botón acción ──────────────────────────────────────────
        ctk.CTkLabel(self, text="3. ACCIÓN DE PROCESAMIENTO", font=("", 13, "bold")).pack(
            anchor="w", padx=20, pady=(14, 2)
        )

        self.generate_btn = ctk.CTkButton(
            self,
            text="⚡  GENERAR VIDEO COMPILADO",
            height=44,
            font=("", 14, "bold"),
            command=self._on_generate,
        )
        self.generate_btn.pack(fill="x", padx=20, pady=6)

        # ── Log / Consola ────────────────────────────────────────────────────
        ctk.CTkLabel(self, text="Log / Consola:", font=("", 12)).pack(
            anchor="w", padx=20, pady=(10, 2)
        )

        self.log_box = ctk.CTkTextbox(self, height=130, state="disabled", font=("Courier", 11))
        self.log_box.pack(fill="both", expand=True, padx=20, pady=(0, 16))

    def _build_audio_layers_section(self):
        """Construye los widgets de la sección 'Capas de Audio' dentro de self._audio_layers_section."""
        s = self._audio_layers_section

        ctk.CTkLabel(s, text="CAPAS DE AUDIO", font=("", 12, "bold")).pack(
            anchor="w", padx=10, pady=(8, 2)
        )

        # ── Botones de preview ───────────────────────────────────────────────
        preview_row = ctk.CTkFrame(s, fg_color="transparent")
        preview_row.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkButton(
            preview_row, text="▶  Ver video original", width=160, height=30,
            command=self._open_video_preview,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            preview_row, text="⚡  Preview de mezcla", width=160, height=30,
            fg_color=("#2d6a4f", "#1b4332"), hover_color=("#40916c", "#2d6a4f"),
            command=self._on_generate,
        ).pack(side="left")

        # ── Audio original ───────────────────────────────────────────────────
        orig_frame = ctk.CTkFrame(s)
        orig_frame.pack(fill="x", padx=10, pady=4)

        self._keep_orig_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            orig_frame,
            text="Mantener audio original del video",
            variable=self._keep_orig_var,
            command=self._on_keep_orig_toggle,
            width=220,
        ).pack(side="left", padx=(10, 12))

        ctk.CTkLabel(orig_frame, text="Vol:", width=30).pack(side="left")
        self._orig_vol_label = ctk.CTkLabel(orig_frame, text="1.00", width=38)
        self._orig_vol_slider = ctk.CTkSlider(
            orig_frame,
            from_=0.0,
            to=1.0,
            width=120,
            command=lambda v: self._orig_vol_label.configure(text=f"{float(v):.2f}"),
        )
        self._orig_vol_slider.set(1.0)
        self._orig_vol_slider.pack(side="left", padx=4)
        self._orig_vol_label.pack(side="left")

        # ── Música de fondo ──────────────────────────────────────────────────
        ctk.CTkLabel(s, text="Música de fondo", font=("", 11, "bold")).pack(
            anchor="w", padx=14, pady=(10, 2)
        )

        bg_file_frame = ctk.CTkFrame(s)
        bg_file_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(bg_file_frame, text="Archivo:", width=65).pack(side="left", padx=(10, 4))
        self._bg_path_entry = ctk.CTkEntry(
            bg_file_frame, placeholder_text="Ruta del archivo de música…"
        )
        self._bg_path_entry.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(
            bg_file_frame, text="Seleccionar", width=110, command=self._pick_bg_music
        ).pack(side="left", padx=(4, 10))

        bg_url_frame = ctk.CTkFrame(s)
        bg_url_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(bg_url_frame, text="URL YT:", width=65).pack(side="left", padx=(10, 4))
        self._bg_url_entry = ctk.CTkEntry(
            bg_url_frame,
            placeholder_text="https://www.youtube.com/watch?v=… (tiene prioridad sobre el archivo)",
        )
        self._bg_url_entry.pack(side="left", fill="x", expand=True, padx=(4, 10))

        bg_url_start_frame = ctk.CTkFrame(s)
        bg_url_start_frame.pack(fill="x", padx=10, pady=2)
        ctk.CTkLabel(bg_url_start_frame, text="Inicio YT (MM:SS):", width=130).pack(
            side="left", padx=(10, 4)
        )
        self._bg_url_start_entry = ctk.CTkEntry(
            bg_url_start_frame, placeholder_text="00:00", width=90
        )
        self._bg_url_start_entry.pack(side="left", padx=(4, 10))

        bg_params_frame = ctk.CTkFrame(s)
        bg_params_frame.pack(fill="x", padx=10, pady=2)

        ctk.CTkLabel(bg_params_frame, text="Vol:", width=30).pack(side="left", padx=(10, 4))
        self._bg_vol_label = ctk.CTkLabel(bg_params_frame, text="0.50", width=38)
        self._bg_vol_slider = ctk.CTkSlider(
            bg_params_frame,
            from_=0.0,
            to=1.0,
            width=110,
            command=lambda v: self._bg_vol_label.configure(text=f"{float(v):.2f}"),
        )
        self._bg_vol_slider.set(0.5)
        self._bg_vol_slider.pack(side="left", padx=2)
        self._bg_vol_label.pack(side="left", padx=(2, 14))

        ctk.CTkLabel(bg_params_frame, text="Fade in (s):", width=75).pack(side="left")
        self._bg_fade_in_entry = ctk.CTkEntry(bg_params_frame, width=48, placeholder_text="0")
        self._bg_fade_in_entry.insert(0, "0")
        self._bg_fade_in_entry.pack(side="left", padx=4)

        ctk.CTkLabel(bg_params_frame, text="Fade out (s):", width=80).pack(side="left")
        self._bg_fade_out_entry = ctk.CTkEntry(bg_params_frame, width=48, placeholder_text="0")
        self._bg_fade_out_entry.insert(0, "0")
        self._bg_fade_out_entry.pack(side="left", padx=4)

        self._bg_loop_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            bg_params_frame, text="Loop", variable=self._bg_loop_var, width=70
        ).pack(side="left", padx=(10, 6))

        # ── Efectos de sonido ────────────────────────────────────────────────
        sfx_header = ctk.CTkFrame(s)
        sfx_header.pack(fill="x", padx=10, pady=(10, 2))
        ctk.CTkLabel(sfx_header, text="Efectos de sonido", font=("", 11, "bold")).pack(
            side="left", padx=(4, 0)
        )
        ctk.CTkButton(
            sfx_header, text="＋ Agregar SFX", width=120, height=26, command=self._add_sfx_row
        ).pack(side="right", padx=(0, 4))

        # Cabecera de columnas
        col_header = ctk.CTkFrame(s)
        col_header.pack(fill="x", padx=10, pady=(0, 1))
        ctk.CTkLabel(col_header, text="Archivo", text_color="gray", font=("", 10)).pack(
            side="left", padx=(10, 0), expand=True, anchor="w"
        )
        ctk.CTkLabel(col_header, text="Inicio", text_color="gray", font=("", 10), width=68).pack(
            side="left"
        )
        ctk.CTkLabel(col_header, text="Volumen", text_color="gray", font=("", 10), width=120).pack(
            side="left"
        )

        # Contenedor para filas SFX (la sección padre ya tiene scroll)
        self._sfx_list_frame = ctk.CTkFrame(s)
        self._sfx_list_frame.pack(fill="x", padx=10, pady=(0, 8))

    def _build_vyt_sfx_section(self):
        """Construye la sección 'Video + SFX': volumen YT, audio original y filas de SFX."""
        s = self._vyt_sfx_section

        ctk.CTkLabel(s, text="AUDIO Y EFECTOS DE SONIDO", font=("", 12, "bold")).pack(
            anchor="w", padx=10, pady=(8, 2)
        )

        # ── Botones de preview ───────────────────────────────────────────────
        preview_row = ctk.CTkFrame(s, fg_color="transparent")
        preview_row.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkButton(
            preview_row, text="▶  Ver video original", width=160, height=30,
            command=self._open_video_preview,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            preview_row, text="⚡  Preview de mezcla", width=160, height=30,
            fg_color=("#2d6a4f", "#1b4332"), hover_color=("#40916c", "#2d6a4f"),
            command=self._on_generate,
        ).pack(side="left")

        # ── Volumen audio YouTube ────────────────────────────────────────────
        yt_vol_frame = ctk.CTkFrame(s)
        yt_vol_frame.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(yt_vol_frame, text="Volumen audio YT:", width=145).pack(side="left", padx=(10, 4))
        self._vyt_yt_vol_label = ctk.CTkLabel(yt_vol_frame, text="1.00", width=38)
        self._vyt_yt_vol_slider = ctk.CTkSlider(
            yt_vol_frame,
            from_=0.0,
            to=1.0,
            width=120,
            command=lambda v: self._vyt_yt_vol_label.configure(text=f"{float(v):.2f}"),
        )
        self._vyt_yt_vol_slider.set(1.0)
        self._vyt_yt_vol_slider.pack(side="left", padx=4)
        self._vyt_yt_vol_label.pack(side="left")

        # ── Audio original del video ─────────────────────────────────────────
        orig_frame = ctk.CTkFrame(s)
        orig_frame.pack(fill="x", padx=10, pady=4)
        self._vyt_keep_orig_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            orig_frame,
            text="Mantener audio original del video",
            variable=self._vyt_keep_orig_var,
            command=self._on_vyt_keep_orig_toggle,
            width=220,
        ).pack(side="left", padx=(10, 12))
        ctk.CTkLabel(orig_frame, text="Vol:", width=30).pack(side="left")
        self._vyt_orig_vol_label = ctk.CTkLabel(orig_frame, text="0.30", width=38)
        self._vyt_orig_vol_slider = ctk.CTkSlider(
            orig_frame,
            from_=0.0,
            to=1.0,
            width=120,
            state="disabled",
            command=lambda v: self._vyt_orig_vol_label.configure(text=f"{float(v):.2f}"),
        )
        self._vyt_orig_vol_slider.set(0.3)
        self._vyt_orig_vol_slider.pack(side="left", padx=4)
        self._vyt_orig_vol_label.pack(side="left")

        # ── Efectos de sonido ────────────────────────────────────────────────
        sfx_header = ctk.CTkFrame(s)
        sfx_header.pack(fill="x", padx=10, pady=(10, 2))
        ctk.CTkLabel(sfx_header, text="Efectos de sonido", font=("", 11, "bold")).pack(
            side="left", padx=(4, 0)
        )
        ctk.CTkButton(
            sfx_header, text="＋ Agregar SFX", width=120, height=26, command=self._add_vyt_sfx_row
        ).pack(side="right", padx=(0, 4))

        col_header = ctk.CTkFrame(s)
        col_header.pack(fill="x", padx=10, pady=(0, 1))
        ctk.CTkLabel(col_header, text="Archivo", text_color="gray", font=("", 10)).pack(
            side="left", padx=(10, 0), expand=True, anchor="w"
        )
        ctk.CTkLabel(col_header, text="Inicio", text_color="gray", font=("", 10), width=68).pack(
            side="left"
        )
        ctk.CTkLabel(col_header, text="Volumen", text_color="gray", font=("", 10), width=120).pack(
            side="left"
        )

        self._vyt_sfx_list_frame = ctk.CTkFrame(s)
        self._vyt_sfx_list_frame.pack(fill="x", padx=10, pady=(0, 8))

    # ─────────────────────────────────────────────── helpers ──────────────────

    def _on_keep_orig_toggle(self):
        state = "normal" if self._keep_orig_var.get() else "disabled"
        self._orig_vol_slider.configure(state=state)

    def _on_vyt_keep_orig_toggle(self):
        state = "normal" if self._vyt_keep_orig_var.get() else "disabled"
        self._vyt_orig_vol_slider.configure(state=state)

    def _add_vyt_sfx_row(self):
        """Agrega una fila de SFX al contenedor del modo Video + SFX."""
        row_frame = ctk.CTkFrame(self._vyt_sfx_list_frame)
        row_frame.pack(fill="x", pady=2, padx=2)

        path_entry = ctk.CTkEntry(row_frame, placeholder_text="Ruta del SFX…")
        path_entry.pack(side="left", fill="x", expand=True, padx=(4, 2))

        def pick_sfx(entry=path_entry):
            p = filedialog.askopenfilename(
                title="Seleccionar efecto de sonido",
                filetypes=[("Audio", _AUDIO_EXTENSIONS), ("Todos", "*.*")],
            )
            if p:
                entry.delete(0, "end")
                entry.insert(0, p)

        ctk.CTkButton(row_frame, text="…", width=32, command=pick_sfx).pack(side="left", padx=2)

        start_entry = ctk.CTkEntry(row_frame, placeholder_text="00:00", width=68)
        start_entry.pack(side="left", padx=4)

        vol_label = ctk.CTkLabel(row_frame, text="1.00", width=36)
        vol_slider = ctk.CTkSlider(
            row_frame,
            from_=0.0,
            to=1.0,
            width=90,
            command=lambda v, lbl=vol_label: lbl.configure(text=f"{float(v):.2f}"),
        )
        vol_slider.set(1.0)
        vol_slider.pack(side="left", padx=2)
        vol_label.pack(side="left", padx=2)

        row_data = {
            "frame": row_frame,
            "path": path_entry,
            "start": start_entry,
            "volume": vol_slider,
        }

        def remove_row(rd=row_data):
            rd["frame"].destroy()
            self._vyt_sfx_rows.remove(rd)

        ctk.CTkButton(
            row_frame, text="✕", width=30, fg_color="#8B0000",
            hover_color="#B22222", command=remove_row
        ).pack(side="left", padx=(2, 4))

        self._vyt_sfx_rows.append(row_data)

    def _on_mode_change(self, value: str):
        is_video = value == "Video"
        is_compose = value == "Video + Imagen"
        is_audio_layers = value == "Capas de Audio"
        is_vyt_sfx = value == "Video + SFX"

        self._media_path = ""
        self.media_entry.delete(0, "end")

        # Ocultar todo lo que puede ser opcional
        self.duration_hint.pack_forget()
        self._compose_section.pack_forget()
        self._transitions_section.pack_forget()
        self._audio_layers_section.pack_forget()
        self._vyt_sfx_section.pack_forget()
        self.url_frame.pack_forget()
        self._timeline_section_label.pack_forget()
        self._timeline_frame.pack_forget()
        self._fmt_frame.pack_forget()

        if is_audio_layers:
            self.media_label.configure(text="Video:")
            self.media_entry.configure(placeholder_text="Ruta del video a procesar…")
            self._audio_layers_section.pack(
                fill="x", padx=20, pady=6, after=self.media_frame
            )
            self.generate_btn.configure(text="⚡  MEZCLAR CAPAS DE AUDIO")
            self.geometry("680x820")

        elif is_vyt_sfx:
            self.media_label.configure(text="Video:")
            self.media_entry.configure(placeholder_text="Ruta del video local…")
            self.url_frame.pack(fill="x", padx=20, pady=6, after=self.media_frame)
            self._timeline_section_label.pack(
                anchor="w", padx=20, pady=(14, 2), after=self.url_frame
            )
            self._timeline_frame.pack(
                fill="x", padx=20, pady=6, after=self._timeline_section_label
            )
            self._vyt_sfx_section.pack(
                fill="x", padx=20, pady=6, after=self._timeline_frame
            )
            self.generate_btn.configure(text="⚡  GENERAR VIDEO + AUDIO YT + SFX")
            self.geometry("680x820")

        else:
            # Restaurar URL frame y sección de timeline para los otros modos
            self.url_frame.pack(fill="x", padx=20, pady=6, after=self.media_frame)
            self._timeline_section_label.pack(anchor="w", padx=20, pady=(14, 2))
            self._timeline_frame.pack(fill="x", padx=20, pady=6)
            self._fmt_frame.pack(fill="x", padx=20, pady=6)
            self.generate_btn.configure(text="⚡  GENERAR VIDEO COMPILADO")

            if is_video:
                self.media_label.configure(text="Video:")
                self.media_entry.configure(placeholder_text="Ruta del video original…")
                self.duration_hint.pack(anchor="w", padx=20)
                self.geometry("680x700")
            elif is_compose:
                self.media_label.configure(text="Imagen:")
                self.media_entry.configure(placeholder_text="Ruta de la imagen…")
                self._compose_section.pack(fill="x", padx=20, pady=6, after=self.url_frame)
                self._transitions_section.pack(
                    fill="x", padx=20, pady=6, after=self._compose_section
                )
                self.geometry("680x920")
            else:  # Imagen
                self.media_label.configure(text="Imagen:")
                self.media_entry.configure(placeholder_text="Ruta de la imagen…")
                self.geometry("680x700")

    def _on_mute_toggle(self):
        if self._mute_var.get():
            self.url_entry.configure(state="disabled", placeholder_text="No requerida en modo silencio")
        else:
            self.url_entry.configure(
                state="normal", placeholder_text="https://www.youtube.com/watch?v=…"
            )

    def _on_outro_toggle(self):
        if self._show_outro_var.get():
            self._outro_frame.pack(fill="x", padx=10, pady=4)
        else:
            self._outro_frame.pack_forget()

    def _pick_media(self):
        mode = self._mode_var.get()
        if mode in ("Video", "Capas de Audio"):
            filetypes = [("Videos", _VIDEO_EXTENSIONS), ("Todos", "*.*")]
            title = "Seleccionar video"
        else:
            filetypes = [("Imágenes", _IMAGE_EXTENSIONS), ("Todos", "*.*")]
            title = "Seleccionar imagen"
        path = filedialog.askopenfilename(title=title, filetypes=filetypes)
        if path:
            self._media_path = path
            self.media_entry.delete(0, "end")
            self.media_entry.insert(0, path)

    def _pick_compose_image(self):
        path = filedialog.askopenfilename(
            title="Seleccionar imagen cortinilla",
            filetypes=[("Imágenes", _IMAGE_EXTENSIONS), ("Todos", "*.*")],
        )
        if path:
            self._compose_image_path = path
            self.compose_img_entry.delete(0, "end")
            self.compose_img_entry.insert(0, path)

    def _pick_compose_video(self):
        path = filedialog.askopenfilename(
            title="Seleccionar video principal",
            filetypes=[("Videos", _VIDEO_EXTENSIONS), ("Todos", "*.*")],
        )
        if path:
            self._compose_video_path = path
            self.compose_vid_entry.delete(0, "end")
            self.compose_vid_entry.insert(0, path)

    def _pick_bg_music(self):
        path = filedialog.askopenfilename(
            title="Seleccionar música de fondo",
            filetypes=[("Audio", _AUDIO_EXTENSIONS), ("Todos", "*.*")],
        )
        if path:
            self._bg_music_path = path
            self._bg_path_entry.delete(0, "end")
            self._bg_path_entry.insert(0, path)

    # ──────────────────────────────────── preview / player ───────────────────

    def _get_sfx_markers(self) -> list[dict]:
        """Recoge los marcadores de SFX del modo activo para el timeline."""
        mode = self._mode_var.get()
        rows = self._sfx_rows if mode == "Capas de Audio" else self._vyt_sfx_rows
        markers = []
        for i, row in enumerate(rows):
            sfx_path = row["path"].get().strip()
            start_str = row["start"].get().strip() or "00:00"
            if sfx_path:
                name = os.path.splitext(os.path.basename(sfx_path))[0][:14]
            else:
                name = f"SFX {i + 1}"
            markers.append({"start_secs": _parse_start_secs(start_str), "name": name})
        return markers

    def _open_video_preview(self):
        """Abre la ventana de preview con el video seleccionado y los marcadores actuales."""
        video_path = self.media_entry.get().strip()
        if not video_path or not os.path.isfile(video_path):
            self._log("[ERROR] Selecciona un video primero.")
            return
        from gui.player import VideoPreviewWindow
        VideoPreviewWindow(self, video_path, self._get_sfx_markers())

    def _open_mix_preview(self):
        """Lanza el pipeline normal y abre el resultado en el player."""
        # Guarda el callback original y lo reemplaza para abrir en el player
        self._preview_on_done = True
        self._on_generate()

    def _add_sfx_row(self):
        """Agrega una fila de SFX al contenedor scrollable."""
        row_frame = ctk.CTkFrame(self._sfx_list_frame)
        row_frame.pack(fill="x", pady=2, padx=2)

        path_entry = ctk.CTkEntry(row_frame, placeholder_text="Ruta del SFX…")
        path_entry.pack(side="left", fill="x", expand=True, padx=(4, 2))

        def pick_sfx(entry=path_entry):
            p = filedialog.askopenfilename(
                title="Seleccionar efecto de sonido",
                filetypes=[("Audio", _AUDIO_EXTENSIONS), ("Todos", "*.*")],
            )
            if p:
                entry.delete(0, "end")
                entry.insert(0, p)

        ctk.CTkButton(row_frame, text="…", width=32, command=pick_sfx).pack(side="left", padx=2)

        start_entry = ctk.CTkEntry(row_frame, placeholder_text="00:00", width=68)
        start_entry.pack(side="left", padx=4)

        vol_label = ctk.CTkLabel(row_frame, text="1.00", width=36)
        vol_slider = ctk.CTkSlider(
            row_frame,
            from_=0.0,
            to=1.0,
            width=90,
            command=lambda v, lbl=vol_label: lbl.configure(text=f"{float(v):.2f}"),
        )
        vol_slider.set(1.0)
        vol_slider.pack(side="left", padx=2)
        vol_label.pack(side="left", padx=2)

        row_data = {
            "frame": row_frame,
            "path": path_entry,
            "start": start_entry,
            "volume": vol_slider,
        }

        def remove_row(rd=row_data):
            rd["frame"].destroy()
            self._sfx_rows.remove(rd)

        ctk.CTkButton(
            row_frame, text="✕", width=30, fg_color="#8B0000",
            hover_color="#B22222", command=remove_row
        ).pack(side="left", padx=(2, 4))

        self._sfx_rows.append(row_data)

    def _log(self, msg: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_status(self, msg: str, color="gray"):
        self.status_label.configure(text=msg, text_color=color)

    def _set_ui_busy(self, busy: bool):
        state = "disabled" if busy else "normal"
        self.generate_btn.configure(state=state)

    # ─────────────────────────────────────────────── pipeline ─────────────────

    def _on_generate(self):
        mode = self._mode_var.get()

        # ── Modo Video + SFX ─────────────────────────────────────────────────
        if mode == "Video + SFX":
            video_path = self.media_entry.get().strip()
            if not video_path or not os.path.isfile(video_path):
                self._log("[ERROR] Selecciona un video válido.")
                return

            mute = self._mute_var.get()
            url = self.url_entry.get().strip()
            start = self.start_entry.get().strip() or "00:00"

            if not mute and not url.startswith("http"):
                self._log("[ERROR] Ingresa una URL válida o activa el modo silencio.")
                return

            sfx_layers = []
            for i, row in enumerate(self._vyt_sfx_rows):
                sfx_path = row["path"].get().strip()
                sfx_start = row["start"].get().strip() or "0"
                sfx_vol = float(row["volume"].get())
                if not sfx_path or not os.path.isfile(sfx_path):
                    self._log(f"[ERROR] Fila SFX {i + 1}: archivo no válido.")
                    return
                sfx_layers.append({"path": sfx_path, "start": sfx_start, "volume": sfx_vol})
            sfx_layers.sort(key=lambda x: _parse_start_secs(x["start"]))

            keep_orig = self._vyt_keep_orig_var.get()
            orig_vol = float(self._vyt_orig_vol_slider.get())
            yt_vol = float(self._vyt_yt_vol_slider.get())

            if mute and not keep_orig and not sfx_layers:
                self._log("[ERROR] En modo silencio activa 'Mantener audio original' o agrega SFX.")
                return

            self._set_ui_busy(True)
            self.progress_bar.set(0)
            threading.Thread(
                target=self._pipeline_vyt_sfx,
                kwargs={
                    "video_path": video_path,
                    "url": url,
                    "start": start,
                    "mute": mute,
                    "sfx_layers": sfx_layers,
                    "keep_original_audio": keep_orig,
                    "original_audio_volume": orig_vol,
                    "yt_audio_volume": yt_vol,
                },
                daemon=True,
            ).start()
            return

        # ── Modo Capas de Audio ──────────────────────────────────────────────
        if mode == "Capas de Audio":
            video_path = self.media_entry.get().strip()
            if not video_path or not os.path.isfile(video_path):
                self._log("[ERROR] Selecciona un video válido.")
                return

            # Construir sfx_layers desde las filas
            sfx_layers = []
            for i, row in enumerate(self._sfx_rows):
                sfx_path = row["path"].get().strip()
                sfx_start = row["start"].get().strip() or "00:00"
                sfx_vol = float(row["volume"].get())
                if not sfx_path or not os.path.isfile(sfx_path):
                    self._log(f"[ERROR] Fila SFX {i + 1}: archivo no válido.")
                    return
                sfx_layers.append({
                    "path": sfx_path,
                    "start": sfx_start,
                    "volume": sfx_vol,
                })
            sfx_layers.sort(key=lambda x: _parse_start_secs(x["start"]))

            # Construir background_music (URL YT tiene prioridad sobre archivo local)
            bg_url = self._bg_url_entry.get().strip()
            bg_path = self._bg_path_entry.get().strip()
            bg_url_start = self._bg_url_start_entry.get().strip() or "00:00"

            try:
                fade_in = float(self._bg_fade_in_entry.get().strip() or "0")
                fade_out = float(self._bg_fade_out_entry.get().strip() or "0")
            except ValueError:
                self._log("[ERROR] Los valores de fade in/out deben ser números.")
                return

            bg_params = {
                "volume": float(self._bg_vol_slider.get()),
                "fade_in": fade_in,
                "fade_out": fade_out,
                "loop": self._bg_loop_var.get(),
            }

            if bg_url and not bg_url.startswith("http"):
                self._log("[ERROR] La URL de música de fondo no es válida.")
                return
            if not bg_url and bg_path and not os.path.isfile(bg_path):
                self._log("[ERROR] El archivo de música de fondo no existe.")
                return

            keep_orig = self._keep_orig_var.get()
            orig_vol = float(self._orig_vol_slider.get())

            has_bg = bool(bg_url or bg_path)
            if not keep_orig and not has_bg and not sfx_layers:
                self._log("[ERROR] Activa al menos una capa de audio (original, música o SFX).")
                return

            self._set_ui_busy(True)
            self.progress_bar.set(0)
            threading.Thread(
                target=self._pipeline_audio_layers,
                kwargs={
                    "video_path": video_path,
                    "sfx_layers": sfx_layers,
                    "bg_url": bg_url,
                    "bg_url_start": bg_url_start,
                    "bg_local_path": bg_path,
                    "bg_params": bg_params,
                    "keep_original_audio": keep_orig,
                    "original_audio_volume": orig_vol,
                },
                daemon=True,
            ).start()
            return

        # ── Modos con URL de audio ───────────────────────────────────────────
        is_video = mode == "Video"
        is_compose = mode == "Video + Imagen"
        mute = self._mute_var.get()
        url = self.url_entry.get().strip()
        start = self.start_entry.get().strip() or "00:00"
        duration_str = self.duration_entry.get().strip()

        if not mute and not url.startswith("http"):
            self._log("[ERROR] Ingresa una URL válida o activa el modo silencio.")
            return

        out_w, out_h = OUTPUT_FORMATS[self._fmt_var.get()]

        # ── Modo Video + Imagen ──────────────────────────────────────────────
        if is_compose:
            compose_image = self._compose_image_path
            compose_video = self._compose_video_path

            if not compose_image or not os.path.isfile(compose_image):
                self._log("[ERROR] Selecciona una imagen cortinilla válida.")
                return
            if not compose_video or not os.path.isfile(compose_video):
                self._log("[ERROR] Selecciona un video principal válido.")
                return

            try:
                intro_dur = float(self.intro_dur_entry.get().strip())
                trans_dur = float(self.trans_dur_entry.get().strip())
            except ValueError:
                self._log("[ERROR] Las duraciones de intro y transición deben ser números válidos.")
                return

            if intro_dur <= trans_dur:
                self._log(
                    f"[ERROR] La duración de intro ({intro_dur}s) debe ser mayor "
                    f"que la duración de transición ({trans_dur}s)."
                )
                return

            show_outro = self._show_outro_var.get()
            outro_dur = 0.0
            if show_outro:
                try:
                    outro_dur = float(self.outro_dur_entry.get().strip())
                except ValueError:
                    self._log("[ERROR] La duración de outro debe ser un número válido.")
                    return
                if outro_dur <= trans_dur:
                    self._log(
                        f"[ERROR] La duración de outro ({outro_dur}s) debe ser mayor "
                        f"que la duración de transición ({trans_dur}s)."
                    )
                    return

                try:
                    vid_dur = get_video_duration(compose_video)
                    outro_offset = intro_dur + vid_dur - 2 * trans_dur
                    intro_offset = intro_dur - trans_dur
                    if outro_offset <= intro_offset:
                        self._log(
                            f"[ERROR] El video ({vid_dur:.1f}s) es muy corto para las duraciones "
                            f"configuradas. Reduce la duración de intro/transición."
                        )
                        return
                except Exception as e:
                    self._log(f"[ADVERTENCIA] No se pudo validar duración del video: {e}")

            intro_trans = TRANSITIONS[self._intro_trans_var.get()]
            outro_trans = TRANSITIONS[self._outro_trans_var.get()]

            self._set_ui_busy(True)
            self.progress_bar.set(0)
            threading.Thread(
                target=self._pipeline,
                kwargs={
                    "media": None,
                    "url": url,
                    "start": start,
                    "duration": None,
                    "mute": mute,
                    "is_video": False,
                    "is_compose": True,
                    "compose_image": compose_image,
                    "compose_video": compose_video,
                    "intro_dur": intro_dur,
                    "intro_trans": intro_trans,
                    "trans_dur": trans_dur,
                    "show_outro": show_outro,
                    "outro_dur": outro_dur,
                    "outro_trans": outro_trans,
                    "out_w": out_w,
                    "out_h": out_h,
                },
                daemon=True,
            ).start()
            return

        # ── Modos Imagen y Video ─────────────────────────────────────────────
        media = self.media_entry.get().strip()
        if not media or not os.path.isfile(media):
            label = "video" if is_video else "imagen"
            self._log(f"[ERROR] Selecciona un archivo de {label} válido.")
            return

        duration = None
        if duration_str:
            try:
                duration = int(duration_str)
                if duration <= 0:
                    raise ValueError
            except ValueError:
                self._log("[ERROR] La duración debe ser un número entero positivo.")
                return
        elif not is_video:
            self._log("[ERROR] En modo Imagen la duración es obligatoria.")
            return

        self._set_ui_busy(True)
        self.progress_bar.set(0)
        threading.Thread(
            target=self._pipeline,
            kwargs={
                "media": media,
                "url": url,
                "start": start,
                "duration": duration,
                "mute": mute,
                "is_video": is_video,
                "is_compose": False,
                "out_w": out_w,
                "out_h": out_h,
            },
            daemon=True,
        ).start()

    # ──────────────────────────────────────────── resultado / preview ─────────

    def _open_result_in_player(self, output_path: str):
        """Abre el video resultante en el player con los marcadores de SFX activos."""
        from gui.player import VideoPreviewWindow
        VideoPreviewWindow(self, output_path, self._get_sfx_markers(), title="Preview de mezcla")

    def _show_result_window(self, output_path: str):
        """Abre una ventana con la miniatura, metadata y acciones del video generado."""
        win = ctk.CTkToplevel(self)
        win.title("Resultado")
        win.geometry("520x240")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        win.grab_set()

        # ── Cabecera ─────────────────────────────────────────────────────────
        ctk.CTkLabel(win, text="Video generado correctamente", font=("", 13, "bold"),
                     text_color="#4CAF50").pack(anchor="w", padx=16, pady=(14, 6))

        content = ctk.CTkFrame(win)
        content.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        # ── Miniatura (placeholder hasta que cargue) ──────────────────────────
        self._result_thumb = ctk.CTkLabel(content, text="…", width=160, height=100,
                                          fg_color=("#cccccc", "#333333"), corner_radius=6)
        self._result_thumb.pack(side="left", padx=(10, 12), pady=10)

        # ── Info + botones ────────────────────────────────────────────────────
        info = ctk.CTkFrame(content, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, pady=10)

        self._result_name = ctk.CTkLabel(
            info, text=os.path.basename(output_path),
            font=("", 11, "bold"), anchor="w", wraplength=290,
        )
        self._result_name.pack(anchor="w", padx=4, pady=(0, 4))

        self._result_meta = ctk.CTkLabel(
            info, text="Cargando metadata…", text_color="gray",
            font=("", 11), anchor="w", justify="left",
        )
        self._result_meta.pack(anchor="w", padx=4)

        btn_row = ctk.CTkFrame(info, fg_color="transparent")
        btn_row.pack(anchor="w", pady=(12, 0))

        ctk.CTkButton(
            btn_row, text="▶  Abrir", width=110,
            command=lambda: subprocess.Popen(["open", output_path]),
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row, text="📂  Mostrar en Finder", width=160,
            fg_color=("#555", "#444"),
            hover_color=("#666", "#555"),
            command=lambda: subprocess.Popen(["open", "-R", output_path]),
        ).pack(side="left")

        # ── Extrae thumbnail + metadata en background ─────────────────────────
        def _load():
            try:
                dur = get_video_duration(output_path)
                w, h = get_video_dimensions(output_path)
                size_mb = os.path.getsize(output_path) / (1024 * 1024)
                mins, secs = divmod(int(dur), 60)
                meta = f"Duración:    {mins}:{secs:02d}\nResolución: {w} × {h}\nTamaño:      {size_mb:.1f} MB"
            except Exception:
                meta = "(no se pudo leer metadata)"
                dur = 2.0

            thumb_path = os.path.join(TEMP_DIR, "_preview_thumb.jpg")
            img_ctk = None
            try:
                os.makedirs(TEMP_DIR, exist_ok=True)
                extract_thumbnail(output_path, thumb_path, timestamp=min(1.0, dur * 0.1))
                img = Image.open(thumb_path)
                img.thumbnail((160, 120), Image.LANCZOS)
                img_ctk = ctk.CTkImage(light_image=img, dark_image=img,
                                       size=(img.width, img.height))
            except Exception:
                pass

            def _apply():
                self._result_meta.configure(text=meta)
                if img_ctk:
                    self._result_thumb.configure(image=img_ctk, text="",
                                                 width=img_ctk._size[0],
                                                 height=img_ctk._size[1])
                    self._result_thumb._image = img_ctk  # evitar GC
            win.after(0, _apply)

        threading.Thread(target=_load, daemon=True).start()

    # ─────────────────────────────────────────────── pipelines ────────────────

    def _pipeline_audio_layers(
        self,
        video_path: str,
        sfx_layers: list[dict],
        bg_url: str,
        bg_url_start: str,
        bg_local_path: str,
        bg_params: dict,
        keep_original_audio: bool,
        original_audio_volume: float,
    ):
        try:
            background_music = None

            # ── Música de fondo: URL YT tiene prioridad sobre archivo local ────
            if bg_url:
                self._set_status("Descargando música de fondo (YT)…", "cyan")
                self._log("[INFO] Descargando música de fondo desde YouTube…")
                self.progress_bar.set(0.1)

                def dl_progress(d):
                    if d.get("status") == "downloading":
                        pct = d.get("_percent_str", "").strip()
                        self._log(f"[DL]  {pct}  —  {d.get('_speed_str','')}")

                bg_path = download_audio(bg_url, TEMP_DIR, progress_callback=dl_progress)
                self._log(f"[OK]  Música descargada: {os.path.basename(bg_path)}")
                self.progress_bar.set(0.35)
                background_music = {"path": bg_path, "start": bg_url_start, **bg_params}
            elif bg_local_path:
                background_music = {"path": bg_local_path, **bg_params}

            self._set_status("Mezclando capas de audio…", "yellow")
            self._log("[INFO] Iniciando mezcla de capas de audio con FFmpeg…")
            self.progress_bar.set(0.4)

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            output_path = os.path.join(OUTPUT_DIR, f"audio_mix_{timestamp}.mp4")

            def ff_progress(line):
                if line:
                    self._log(f"[FF]  {line}")

            add_audio_layers(
                video_path=video_path,
                output_path=output_path,
                sfx_layers=sfx_layers,
                background_music=background_music,
                keep_original_audio=keep_original_audio,
                original_audio_volume=original_audio_volume,
                progress_callback=ff_progress,
            )

            self.progress_bar.set(1.0)
            self._log(f"[OK]  Video generado: {output_path}")
            self._set_status(f"Listo → {os.path.basename(output_path)}", "green")
            self.after(0, lambda p=output_path: self._show_result_window(p))

        except Exception as exc:
            self._log(f"[ERROR] {exc}")
            self._set_status("Error durante el procesamiento.", "red")
            self.progress_bar.set(0)

        finally:
            self._set_ui_busy(False)

    def _pipeline_vyt_sfx(
        self,
        video_path: str,
        url: str,
        start: str,
        mute: bool,
        sfx_layers: list[dict],
        keep_original_audio: bool,
        original_audio_volume: float,
        yt_audio_volume: float,
    ):
        try:
            audio_path = None

            if not mute:
                self._set_status("Descargando audio de YouTube…", "cyan")
                self._log("[INFO] Iniciando descarga de audio desde URL…")
                self.progress_bar.set(0.1)

                def dl_progress(d):
                    if d.get("status") == "downloading":
                        pct = d.get("_percent_str", "").strip()
                        self._log(f"[DL]  {pct}  —  {d.get('_speed_str','')}")

                audio_path = download_audio(url, TEMP_DIR, progress_callback=dl_progress)
                self._log(f"[OK]  Audio descargado: {os.path.basename(audio_path)}")
                self.progress_bar.set(0.45)
            else:
                self._log("[INFO] Modo silencio — se omite descarga de audio YT.")
                self.progress_bar.set(0.45)

            self._set_status("Mezclando audio con FFmpeg…", "yellow")
            self._log("[INFO] Iniciando mezcla de capas con FFmpeg…")

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            output_path = os.path.join(OUTPUT_DIR, f"vyt_sfx_{timestamp}.mp4")

            def ff_progress(line):
                if line:
                    self._log(f"[FF]  {line}")

            background_music = None
            if audio_path:
                background_music = {
                    "path": audio_path,
                    "volume": yt_audio_volume,
                    "start": start,
                    "loop": False,
                    "fade_in": 0,
                    "fade_out": 0,
                }

            add_audio_layers(
                video_path=video_path,
                output_path=output_path,
                sfx_layers=sfx_layers,
                background_music=background_music,
                keep_original_audio=keep_original_audio,
                original_audio_volume=original_audio_volume,
                progress_callback=ff_progress,
            )

            self.progress_bar.set(1.0)
            self._log(f"[OK]  Video generado: {output_path}")
            self._set_status(f"Listo → {os.path.basename(output_path)}", "green")
            self.after(0, lambda p=output_path: self._show_result_window(p))

        except Exception as exc:
            self._log(f"[ERROR] {exc}")
            self._set_status("Error durante el procesamiento.", "red")
            self.progress_bar.set(0)

        finally:
            self._set_ui_busy(False)

    def _pipeline(
        self,
        media: str | None,
        url: str,
        start: str,
        duration: int | None,
        mute: bool,
        is_video: bool,
        is_compose: bool = False,
        compose_image: str = "",
        compose_video: str = "",
        intro_dur: float = 2.0,
        intro_trans: str = "fade",
        trans_dur: float = 0.5,
        show_outro: bool = False,
        outro_dur: float = 2.0,
        outro_trans: str = "fade",
        out_w: int = 1080,
        out_h: int = 1920,
    ):
        try:
            audio_path = None

            # ── Paso 1: Descargar audio ──────────────────────────────────────
            if not mute:
                self._set_status("Descargando audio…", "cyan")
                self._log("[INFO] Iniciando descarga de audio desde URL…")
                self.progress_bar.set(0.1)

                def dl_progress(d):
                    if d.get("status") == "downloading":
                        pct = d.get("_percent_str", "").strip()
                        self._log(f"[DL]  {pct}  —  {d.get('_speed_str','')}")

                audio_path = download_audio(url, TEMP_DIR, progress_callback=dl_progress)
                self._log(f"[OK]  Audio descargado: {os.path.basename(audio_path)}")
                self.progress_bar.set(0.5)
            else:
                self._log("[INFO] Modo silencio activado — se omite descarga de audio.")
                self.progress_bar.set(0.5)

            # ── Paso 2: Procesar con FFmpeg ──────────────────────────────────
            self._set_status("Procesando video…", "yellow")
            self._log("[INFO] Iniciando procesamiento con FFmpeg…")

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            output_path = os.path.join(OUTPUT_DIR, f"reel_{timestamp}.mp4")

            def ff_progress(line):
                if line:
                    self._log(f"[FF]  {line}")

            if is_compose:
                compose_video_with_image_transitions(
                    image_path=compose_image,
                    video_path=compose_video,
                    output_path=output_path,
                    intro_duration=intro_dur,
                    intro_transition=intro_trans,
                    transition_duration=trans_dur,
                    show_outro=show_outro,
                    outro_duration=outro_dur,
                    outro_transition=outro_trans,
                    audio_path=audio_path,
                    audio_start=start,
                    out_width=out_w,
                    out_height=out_h,
                    progress_callback=ff_progress,
                    mute=mute,
                )
            elif is_video:
                replace_audio_in_video(
                    video_path=media,
                    audio_path=audio_path,
                    output_path=output_path,
                    audio_start=start,
                    duration=duration,
                    progress_callback=ff_progress,
                    mute=mute,
                )
            else:
                render_video(
                    image_path=media,
                    audio_path=audio_path,
                    output_path=output_path,
                    audio_start=start,
                    duration=duration,
                    out_width=out_w,
                    out_height=out_h,
                    progress_callback=ff_progress,
                    mute=mute,
                )

            self.progress_bar.set(1.0)
            self._log(f"[OK]  Video generado: {output_path}")
            self._set_status(f"Video listo → {os.path.basename(output_path)}", "green")
            self.after(0, lambda p=output_path: self._show_result_window(p))

        except Exception as exc:
            self._log(f"[ERROR] {exc}")
            self._set_status("Error durante el procesamiento.", "red")
            self.progress_bar.set(0)

        finally:
            self._set_ui_busy(False)
