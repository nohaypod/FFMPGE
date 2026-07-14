"""
interface.py — Ventana principal de AV-Merger Studio (CustomTkinter).
"""

import os
import threading
import datetime
import customtkinter as ctk
from tkinter import filedialog

from core.downloader import download_audio
from core.video_engine import (
    render_video,
    replace_audio_in_video,
    compose_video_with_image_transitions,
    get_video_duration,
)

# Tema visual
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

TEMP_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "temp")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "output")

_VIDEO_EXTENSIONS = "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"
_IMAGE_EXTENSIONS = "*.png *.jpg *.jpeg *.webp"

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


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("AV-Merger Studio")
        self.geometry("680x740")
        self.resizable(False, False)
        self._media_path = ""
        self._compose_image_path = ""
        self._compose_video_path = ""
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
            values=["Imagen", "Video", "Video + Imagen"],
            variable=self._mode_var,
            command=self._on_mode_change,
        )
        self.mode_selector.pack(side="left", padx=(4, 10))

        # Media (imagen o video — modos Imagen y Video)
        media_frame = ctk.CTkFrame(self)
        media_frame.pack(fill="x", **pad)

        self.media_label = ctk.CTkLabel(media_frame, text="Imagen:", width=70)
        self.media_label.pack(side="left", padx=(10, 4))
        self.media_entry = ctk.CTkEntry(media_frame, placeholder_text="Ruta de la imagen…")
        self.media_entry.pack(side="left", fill="x", expand=True, padx=4)
        self.media_btn = ctk.CTkButton(
            media_frame, text="Seleccionar", width=110, command=self._pick_media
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

        # ── Sección 2: Timeline ──────────────────────────────────────────────
        ctk.CTkLabel(self, text="2. CONFIGURACIÓN DEL TIMELINE", font=("", 13, "bold")).pack(
            anchor="w", padx=20, pady=(14, 2)
        )

        timeline_frame = ctk.CTkFrame(self)
        timeline_frame.pack(fill="x", **pad)

        ctk.CTkLabel(timeline_frame, text="Inicio audio (MM:SS):", width=160).pack(
            side="left", padx=(10, 4)
        )
        self.start_entry = ctk.CTkEntry(timeline_frame, placeholder_text="00:00", width=90)
        self.start_entry.pack(side="left", padx=4)

        ctk.CTkLabel(timeline_frame, text="Duración (seg):", width=130).pack(
            side="left", padx=(16, 4)
        )
        self.duration_entry = ctk.CTkEntry(timeline_frame, placeholder_text="30", width=70)
        self.duration_entry.pack(side="left", padx=(4, 10))

        # Formato de salida
        fmt_frame = ctk.CTkFrame(self)
        fmt_frame.pack(fill="x", **pad)
        ctk.CTkLabel(fmt_frame, text="Formato salida:", width=120).pack(side="left", padx=(10, 4))
        self._fmt_var = ctk.StringVar(value=list(OUTPUT_FORMATS.keys())[0])
        ctk.CTkOptionMenu(
            fmt_frame,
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

        self.log_box = ctk.CTkTextbox(self, height=180, state="disabled", font=("Courier", 11))
        self.log_box.pack(fill="both", expand=True, padx=20, pady=(0, 16))

    # ─────────────────────────────────────────────── helpers ──────────────────

    def _on_mode_change(self, value: str):
        is_video = value == "Video"
        is_compose = value == "Video + Imagen"

        self._media_path = ""
        self.media_entry.delete(0, "end")
        self.duration_hint.pack_forget()
        self._compose_section.pack_forget()
        self._transitions_section.pack_forget()

        if is_video:
            self.media_label.configure(text="Video:")
            self.media_entry.configure(placeholder_text="Ruta del video original…")
            self.duration_hint.pack(anchor="w", padx=20)
            self.geometry("680x740")
        elif is_compose:
            self.media_label.configure(text="Imagen:")
            self.media_entry.configure(placeholder_text="Ruta de la imagen…")
            self._compose_section.pack(fill="x", padx=20, pady=6, after=self.url_frame)
            self._transitions_section.pack(
                fill="x", padx=20, pady=6, after=self._compose_section
            )
            self.geometry("680x960")
        else:  # Imagen
            self.media_label.configure(text="Imagen:")
            self.media_entry.configure(placeholder_text="Ruta de la imagen…")
            self.geometry("680x740")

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
        if mode == "Video":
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

                # Validación anticipada: verificar que los offsets no se solapen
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
            thread = threading.Thread(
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
            )
            thread.start()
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
        thread = threading.Thread(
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
        )
        thread.start()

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

        except Exception as exc:
            self._log(f"[ERROR] {exc}")
            self._set_status("Error durante el procesamiento.", "red")
            self.progress_bar.set(0)

        finally:
            self._set_ui_busy(False)
