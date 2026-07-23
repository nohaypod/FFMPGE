"""
player.py — Ventana de vista previa de video con timeline y marcadores de SFX.
"""
import os
import subprocess
import tkinter as tk
import customtkinter as ctk

_SFX_COLORS = ["#FF6B6B", "#4ECDC4", "#FFE66D", "#A8E6CF", "#C3A6FF", "#FF8B94", "#FFA07A"]
_TIMELINE_H = 52
_TRACK_Y0, _TRACK_Y1 = 26, 32
_MARKER_TIP_Y = 12
_PAD = 14


class VideoPreviewWindow(ctk.CTkToplevel):
    """
    Ventana flotante con reproductor de video, timeline con marcadores de SFX
    y botón para copiar el tiempo actual al portapapeles.

    Args:
        parent:       Ventana padre.
        video_path:   Ruta al video a previsualizar.
        sfx_markers:  Lista de dicts con {"start_secs": float, "name": str}.
        title:        Título de la ventana.
    """

    def __init__(
        self,
        parent,
        video_path: str,
        sfx_markers: list[dict] | None = None,
        title: str = "Vista Previa",
    ):
        super().__init__(parent)
        self.title(title)
        self.geometry("720x520")
        self.resizable(True, True)
        self.minsize(480, 380)

        self._video_path = video_path
        self._sfx_markers = sfx_markers or []
        self._duration = 0.0
        self._current_time = 0.0
        self._playing = False
        self._has_player = False

        self._build_ui()
        self._load_video()

    # ──────────────────────────────────────────── construcción de UI ──────────

    def _build_ui(self):
        # ── Área de video ──────────────────────────────────────────────────────
        try:
            from tkVideoPlayer import TkinterVideo
            self._player = TkinterVideo(self, scaled=True, keep_aspect=True)
            self._player.pack(fill="both", expand=True, padx=8, pady=(8, 0))
            self._player.bind("<<Duration>>", self._on_duration)
            self._player.bind("<<SecondChanged>>", self._on_second_changed)
            self._player.bind("<<Ended>>", self._on_ended)
            self._has_player = True
        except ImportError:
            placeholder = ctk.CTkFrame(self, fg_color=("#222", "#111"))
            placeholder.pack(fill="both", expand=True, padx=8, pady=(8, 0))
            ctk.CTkLabel(
                placeholder,
                text=(
                    "Reproductor no disponible.\n"
                    "Instala con:  pip install tkvideoplayer\n\n"
                    "El video se ha abierto en tu reproductor externo."
                ),
                text_color="gray",
                font=("", 13),
            ).place(relx=0.5, rely=0.5, anchor="center")

        # ── Timeline canvas ────────────────────────────────────────────────────
        self._canvas = tk.Canvas(
            self, height=_TIMELINE_H, bg="#12122a", highlightthickness=0
        )
        self._canvas.pack(fill="x", padx=8, pady=(6, 0))
        self._canvas.bind("<Button-1>", self._on_timeline_click)
        self._canvas.bind("<Configure>", lambda _: self._draw_timeline())

        # ── Leyenda de marcadores SFX ──────────────────────────────────────────
        if self._sfx_markers:
            legend = ctk.CTkFrame(self, fg_color="transparent")
            legend.pack(fill="x", padx=14, pady=(2, 0))
            for i, sfx in enumerate(self._sfx_markers):
                color = _SFX_COLORS[i % len(_SFX_COLORS)]
                ctk.CTkLabel(
                    legend,
                    text=f"■ {sfx['name']}",
                    text_color=color,
                    font=("", 10),
                ).pack(side="left", padx=(0, 10))

        # ── Barra de controles ─────────────────────────────────────────────────
        ctrl = ctk.CTkFrame(self)
        ctrl.pack(fill="x", padx=8, pady=6)

        self._play_btn = ctk.CTkButton(
            ctrl, text="▶", width=44, command=self._toggle_play,
            state="normal" if self._has_player else "disabled",
        )
        self._play_btn.pack(side="left", padx=(6, 4), pady=4)

        self._time_label = ctk.CTkLabel(
            ctrl, text="0:00 / 0:00", width=120, font=("Courier", 12)
        )
        self._time_label.pack(side="left", padx=(4, 12))

        ctk.CTkButton(
            ctrl, text="📋 Copiar tiempo", width=140, command=self._copy_time
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            ctrl,
            text="Cerrar",
            width=80,
            fg_color=("#555", "#444"),
            hover_color=("#666", "#555"),
            command=self._on_close,
        ).pack(side="right", padx=6)

    # ──────────────────────────────────────────── lógica de reproducción ───────

    def _load_video(self):
        if self._has_player:
            self._player.load(self._video_path)
        else:
            # Abrir en reproductor externo como fallback
            subprocess.Popen(["open", self._video_path])

    def _toggle_play(self):
        if not self._has_player:
            return
        if self._playing:
            self._player.pause()
            self._play_btn.configure(text="▶")
            self._playing = False
        else:
            self._player.play()
            self._play_btn.configure(text="⏸")
            self._playing = True

    # ──────────────────────────────────────────── eventos del player ──────────

    def _on_duration(self, _event):
        try:
            info = self._player.video_info()
            self._duration = float(info.get("duration", 0))
        except Exception:
            self._duration = 0.0
        self._draw_timeline()
        self._update_time_label()

    def _on_second_changed(self, _event):
        try:
            self._current_time = float(self._player.current_duration())
        except Exception:
            return
        self._update_time_label()
        self._move_playhead()

    def _on_ended(self, _event):
        self._playing = False
        self._play_btn.configure(text="▶")

    def _on_timeline_click(self, event):
        if self._duration <= 0:
            return
        w = self._canvas.winfo_width()
        ratio = (event.x - _PAD) / max(1, w - 2 * _PAD)
        ratio = max(0.0, min(1.0, ratio))
        target = ratio * self._duration
        self._current_time = target
        self._update_time_label()
        self._move_playhead()
        if self._has_player:
            try:
                self._player.seek(target)
            except Exception:
                pass

    # ──────────────────────────────────────────── dibujo del timeline ─────────

    def _draw_timeline(self):
        c = self._canvas
        c.delete("all")
        w = c.winfo_width() or 696
        h = _TIMELINE_H

        # Pista de fondo
        c.create_rectangle(
            _PAD, _TRACK_Y0, w - _PAD, _TRACK_Y1,
            fill="#2a2a4a", outline="#3a3a6a",
        )

        # Marcas de tiempo intermedias (cada 10 s o proporcionalmente)
        if self._duration > 0:
            step = _nice_step(self._duration)
            t = step
            while t < self._duration:
                x = _PAD + (w - 2 * _PAD) * t / self._duration
                c.create_line(x, _TRACK_Y0, x, _TRACK_Y1, fill="#444", width=1)
                m, s = divmod(int(t), 60)
                c.create_text(x, _TRACK_Y1 + 6, text=f"{m}:{s:02d}",
                              fill="#555", font=("", 7), anchor="n")
                t += step

        # Marcadores SFX
        for i, sfx in enumerate(self._sfx_markers):
            start = sfx.get("start_secs", 0)
            if self._duration <= 0:
                continue
            x = _PAD + (w - 2 * _PAD) * start / self._duration
            color = _SFX_COLORS[i % len(_SFX_COLORS)]
            # Triángulo indicador
            c.create_polygon(
                x - 5, _TRACK_Y0, x + 5, _TRACK_Y0, x, _MARKER_TIP_Y,
                fill=color, outline="",
            )
            c.create_line(x, _TRACK_Y0, x, _TRACK_Y1, fill=color, width=2)

        # Etiquetas extremos
        c.create_text(_PAD, h - 4, text="0:00", fill="#555", font=("", 7), anchor="sw")
        if self._duration > 0:
            m, s = divmod(int(self._duration), 60)
            c.create_text(w - _PAD, h - 4, text=f"{m}:{s:02d}",
                          fill="#555", font=("", 7), anchor="se")

        # Playhead
        cx = _PAD
        if self._duration > 0:
            cx = _PAD + (w - 2 * _PAD) * self._current_time / self._duration
        self._playhead_id = c.create_line(cx, 8, cx, h - 4, fill="white", width=2)

    def _move_playhead(self):
        if not hasattr(self, "_playhead_id") or self._duration <= 0:
            return
        c = self._canvas
        w = c.winfo_width() or 696
        x = _PAD + (w - 2 * _PAD) * self._current_time / self._duration
        c.coords(self._playhead_id, x, 8, x, _TIMELINE_H - 4)

    def _update_time_label(self):
        mc, sc = divmod(int(self._current_time), 60)
        mt, st = divmod(int(self._duration), 60)
        self._time_label.configure(text=f"{mc}:{sc:02d} / {mt}:{st:02d}")

    # ──────────────────────────────────────────── acciones ────────────────────

    def _copy_time(self):
        m, s = divmod(int(self._current_time), 60)
        ts = f"{m:02d}:{s:02d}"
        self.clipboard_clear()
        self.clipboard_append(ts)
        # Feedback visual breve
        orig = self._time_label.cget("text_color")
        self._time_label.configure(text_color="#4CAF50")
        self.after(700, lambda: self._time_label.configure(text_color=orig))

    def _on_close(self):
        try:
            if self._has_player:
                self._player.stop()
        except Exception:
            pass
        self.destroy()


# ──────────────────────────────────────────── helpers ─────────────────────────

def _nice_step(duration: float) -> float:
    """Retorna un intervalo de tiempo 'redondo' para las marcas del timeline."""
    for step in (5, 10, 15, 30, 60, 120, 300):
        if duration / step <= 12:
            return float(step)
    return 60.0
