# AV-Merger Studio — Documento de Diseño de Software

Este documento detalla la arquitectura, el diseño de la interfaz y las especificaciones técnicas para **AV-Merger Studio**, una herramienta de escritorio automatizada desarrollada en **Python** que integra **FFmpeg** y **yt-dlp** para simplificar la creación de contenidos de video a partir de activos estáticos y flujos de audio de YouTube.

---

## 1. Arquitectura General del Sistema

El sistema sigue un patrón de arquitectura **Modular/Fachada**, separando estrictamente la interfaz gráfica de usuario (GUI) de las operaciones de red (descarga) y del núcleo de procesamiento multimedia (renderizado).

```text
[ Capa de Interfaz (GUI) ] <-- CustomTkinter
          │
          ▼
[ Capa de Control/Orquestación ] <-- main.py / Event Handlers
          │
      ┌───┴────────────────────────┐
      ▼                            ▼
[ Motor de Video ]           [ Descargador API ]
(video_engine.py)             (downloader.py)
      │                            │
      ▼                            ▼
[ Sistema: FFmpeg ]          [ Red: YouTube (yt-dlp) ]
+-----------------------------------------------------------------------+
|  [⚙️] AV-MERGER STUDIO                                          [X]  |
+-----------------------------------------------------------------------+
|                                                                       |
|  1. ACTIVOS DE ENTRADA (INPUTS)                                       |
|  +-----------------------------------+   +-------------------------+  |
|  | Imagen: [ C:/user/fotos/bg.png  ] |   | [🖼️ Seleccionar Imagen] |  |
|  +-----------------------------------+   +-------------------------+  |
|  +-----------------------------------------------------------------+  |
|  | URL de YouTube: [ [https://www.youtube.com/watch?v=](https://www.youtube.com/watch?v=)...         ] |  |
|  +-----------------------------------------------------------------+  |
|                                                                       |
|  2. CONFIGURACIÓN DEL TIMELINE (AUDIO Y VIDEO)                         |
|  Punto de Inicio Audio:                 Duración Final del Video:     |
|  [ 00:01:20 ] (Min:Seg)                 [ 15 ] (Segundos totales)     |
|                                                                       |
|  [======================|||||||||||||||||||=========================]  |
|  Estatus: Configuración de parámetros lista para ejecución.           |
|                                                                       |
|  3. ACCIÓN DE PROCESAMIENTO                                           |
|  +-----------------------------------------------------------------+  |
|  |  [⚡ GENERAR VIDEO COMPILADO]                                    |  |
|  +-----------------------------------------------------------------+  |
|                                                                       |
|  Log/Consola: [ [INFO] Descargando audio desde stream... 34%     ]  |
+-----------------------------------------------------------------------+
av-merger-studio/
│
├── main.py              # Script principal e inicio del loop de la app.
├── requirements.txt     # Listado de dependencias externas pip.
├── .gitignore           # Exclusiones de Git (archivos de salida y carpetas de caché).
│
├── core/                # Módulos encargados de la lógica de procesamiento.
│   ├── __init__.py      # Inicializador de paquete python.
│   ├── downloader.py    # Abstracción e integración de llamadas a yt-dlp.
│   └── video_engine.py  # Abstracción y composición de comandos de FFmpeg.
│
└── gui/                 # Componentes visuales y ventanas.
    ├── __init__.py      # Inicializador de paquete python.
    └── interface.py     # Clase principal de la ventana y lógica de widgets.

---

## 2. Cómo ejecutar en local

### Requisitos previos
- Python 3.10+
- El binario `ffmpeg` ya está incluido en `bin/ffmpeg` (no requiere instalación separada)

### Primera vez (setup)

```bash
# Desde la raíz del proyecto: /Users/aldo/Documents/FFMPGE

# 1. Crear entorno virtual
python3 -m venv .venv

# 2. Activar entorno virtual
source .venv/bin/activate

# 3. Instalar dependencias
pip install -r requirements.txt
```

### Ejecución normal

```bash
# Desde la raíz del proyecto
source .venv/bin/activate
python main.py
```

### Notas de uso
- **Modo Imagen**: selecciona una imagen + URL de audio → genera un video 1080×1920 con esa imagen en loop. La duración es obligatoria.
- **Modo Video**: selecciona un video original + URL de audio → reemplaza el audio sin re-encodear el video. La duración es opcional (vacío = longitud original del video).
- Los archivos de salida se guardan en `output/reel_YYYYMMDD_HHMMSS.mp4`.
- Los audios descargados temporalmente se guardan en `temp/` y pueden borrarse manualmente.