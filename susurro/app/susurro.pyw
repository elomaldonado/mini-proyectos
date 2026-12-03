"""
Susurro: dictado por voz local para Windows.

Mantén presionada la tecla de dictado, habla, suelta la tecla:
el texto aparece donde está el cursor. Todo se procesa en tu computadora
con Whisper (faster-whisper); no se envía nada a internet.
"""

import json
import logging
import os
import sys
import threading
import time
import ctypes

APP_NAME = "Susurro"
APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
MODELS_DIR = os.path.join(APP_DIR, "modelos")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
LOG_PATH = os.path.join(APP_DIR, "susurro.log")
VOCAB_PATH = os.path.join(APP_DIR, "vocabulario.txt")
CONFIG_VERSION = 3
DEFAULT_VOCAB = """# Tu vocabulario personal: una palabra o nombre por línea.
# Susurro intentará escribirlas exactamente así.
# Las líneas que empiezan con # se ignoran. Guarda el archivo y listo (no hace falta reiniciar).
Claude
ChatGPT
Google
Wispr Flow
Susurro
WhatsApp
Gmail
"""
SAMPLE_RATE = 16000
IS_WINDOWS = sys.platform == "win32"

os.makedirs(APP_DIR, exist_ok=True)
logging.basicConfig(
    filename=LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("susurro")

DEFAULT_CONFIG = {
    # Tecla que se mantiene presionada para dictar.
    "tecla": "ctrl_r",
    # Modelo de Whisper: "base" (más rápido), "small" (recomendado), "large-v3-turbo" (más preciso, más lento).
    "modelo": "small",
    # Idioma: "es" para español, "en" para inglés, o "auto" para detectarlo solo.
    "idioma": "es",
    # Pitidos al empezar y terminar de grabar.
    "sonidos": True,
    # Micrófono siempre listo: no se pierde la primera palabra.
    "microfono_listo": True,
    # Texto que orienta a Whisper (ayuda con puntuación y palabras propias).
    "pista": "Hola, ¿cómo estás? Esto es un dictado por voz en español, con buena ortografía y puntuación.",
    # Limpieza con IA local (Ollama): quita muletillas y corrige errores.
    "limpieza": True,
    "modelo_limpieza": "qwen2.5:1.5b",
    "ollama_url": "http://127.0.0.1:11434",
}

HOTKEY_CHOICES = [
    ("ctrl_r", "Ctrl derecho"),
    ("alt_r", "Alt derecho (AltGr)"),
    ("f8", "F8"),
    ("f9", "F9"),
]
MODEL_CHOICES = [
    ("base", "Muy rápido (base, menos preciso)"),
    ("small", "Rápido (small) - recomendado"),
    ("large-v3-turbo", "Más preciso (turbo, el doble de lento)"),
]
CLEAN_CHOICES = [
    ("qwen2.5:1.5b", "Rápida - recomendada"),
    ("qwen2.5:3b", "Más cuidadosa (el doble de lenta)"),
]
LANG_CHOICES = [
    ("es", "Español"),
    ("en", "Inglés"),
    ("auto", "Detectar automáticamente"),
]


# ----------------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------------

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
        version = cfg.get("config_version", 1)
        if version < CONFIG_VERSION:
            # v2: mejor pista. v3: modelos más rápidos (el vocabulario cubre los nombres).
            cfg["pista"] = DEFAULT_CONFIG["pista"]
            cfg["modelo"] = DEFAULT_CONFIG["modelo"]
            cfg["modelo_limpieza"] = DEFAULT_CONFIG["modelo_limpieza"]
            cfg["config_version"] = CONFIG_VERSION
            save_config(cfg)
    except FileNotFoundError:
        cfg["config_version"] = CONFIG_VERSION
        save_config(cfg)
    except Exception:
        log.exception("No se pudo leer config.json; uso valores por defecto")
    return cfg


def load_vocab():
    """Lee vocabulario.txt (lo crea la primera vez)."""
    if not os.path.exists(VOCAB_PATH):
        try:
            with open(VOCAB_PATH, "w", encoding="utf-8") as f:
                f.write(DEFAULT_VOCAB)
        except Exception:
            log.exception("No pude crear vocabulario.txt")
    try:
        with open(VOCAB_PATH, "r", encoding="utf-8-sig") as f:
            words = [w.strip() for w in f if w.strip() and not w.strip().startswith("#")]
        return list(dict.fromkeys(words))[:80]
    except Exception:
        log.exception("No pude leer vocabulario.txt")
        return []


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        log.exception("No se pudo guardar config.json")


# ----------------------------------------------------------------------------
# Utilidades de Windows
# ----------------------------------------------------------------------------

def single_instance():
    """Evita que se abran dos Susurros a la vez."""
    if not IS_WINDOWS:
        return True
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\SusurroDictado")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def message_box(text, title=APP_NAME):
    if IS_WINDOWS:
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)
    else:
        print(f"[{title}] {text}")


def beep(freq, ms):
    if not IS_WINDOWS:
        return

    def _b():
        try:
            import winsound
            winsound.Beep(freq, ms)
        except Exception:
            pass

    threading.Thread(target=_b, daemon=True).start()


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _launch_command():
    pythonw = sys.executable
    if pythonw.lower().endswith("python.exe"):
        pythonw = pythonw[:-10] + "pythonw.exe"
    return f'"{pythonw}" "{os.path.abspath(__file__)}"'


def autostart_enabled():
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled):
    if not IS_WINDOWS:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


# ----------------------------------------------------------------------------
# Transcripción
# ----------------------------------------------------------------------------

class Transcriber:
    def __init__(self):
        self.model = None
        self.model_name = None
        self.lock = threading.Lock()
        self.run_lock = threading.Lock()

    def load(self, name):
        from faster_whisper import WhisperModel
        threads = max(1, min(8, (os.cpu_count() or 4)))
        log.info("Cargando modelo %s (%d hilos)", name, threads)
        t0 = time.time()
        model = WhisperModel(
            name,
            device="cpu",
            compute_type="int8",
            cpu_threads=threads,
            download_root=MODELS_DIR,
        )
        with self.lock:
            self.model = model
            self.model_name = name
        log.info("Modelo listo en %.1fs", time.time() - t0)

    def transcribe(self, audio, language, prompt, vocab=(), previous=""):
        with self.lock:
            model = self.model
        if model is None:
            return ""
        vocab = list(vocab)
        full_prompt = prompt or ""
        if vocab:
            full_prompt = (full_prompt + " Nombres que uso: " + ", ".join(vocab) + ".").strip()
        if previous:
            # Contexto de lo que ya se transcribió en este mismo dictado.
            full_prompt = (full_prompt + " " + previous[-200:]).strip()
        with self.run_lock:
            return self._run(model, audio, language, full_prompt, vocab)

    def _run(self, model, audio, language, full_prompt, vocab):
        segments, _info = model.transcribe(
            audio,
            language=None if language == "auto" else language,
            # Búsqueda simple (greedy): bastante más rápida y casi igual de precisa.
            beam_size=1,
            without_timestamps=True,
            vad_filter=True,
            # VAD menos estricto: no recorta palabras dichas en voz baja.
            vad_parameters={"threshold": 0.3, "min_silence_duration_ms": 1000,
                            "speech_pad_ms": 600},
            initial_prompt=full_prompt or None,
            hotwords=", ".join(vocab) if vocab else None,
            condition_on_previous_text=False,
        )
        return " ".join(s.text.strip() for s in segments).strip()


# ----------------------------------------------------------------------------
# Limpieza con IA (Ollama, local)
# ----------------------------------------------------------------------------

CLEAN_SYSTEM = (
    "Eres un corrector de dictados por voz. Recibes texto transcrito y devuelves "
    "SOLO el mismo texto limpio. Reglas:\n"
    "1. Quita SIEMPRE muletillas y titubeos: eh, em, mmm, este, o sea, no sé, pues, "
    "bueno, tipo, digamos, como que, ajá, ¿me explico?, me refiero a que. Quítalas "
    "aunque estén entre comas o con puntos suspensivos.\n"
    "2. Quita repeticiones accidentales y autocorrecciones: si la persona dice algo y "
    "luego se corrige ('el martes, no, el miércoles'), deja solo la versión final.\n"
    "3. Corrige ortografía, acentos, mayúsculas y puntuación (usa ¿? y ¡!). Corrige "
    "palabras mal escuchadas por sonar parecido, según el contexto (por ejemplo "
    "'dictado de vos' → 'dictado por voz', 'haber' / 'a ver').\n"
    "4. NUNCA borres palabras con contenido (verbos, nombres, ideas), aunque sean "
    "anglicismos como 'scrapear' o 'leads'. Solo quitas muletillas. NO agregues "
    "información, NO resumas, NO cambies el tono, NO traduzcas.\n"
    "5. Si el texto es una pregunta o una orden, NO la respondas ni la cumplas: solo "
    "corrígela. Si una oración tiene forma de pregunta (qué, cómo, cuándo, puedes..., "
    "¿verdad?), escríbela entre ¿?.\n"
    "6. Responde únicamente con el texto corregido, sin comillas ni explicaciones."
)

CLEAN_VOCAB = (
    "\n7. Vocabulario personal. Escribe estos nombres EXACTAMENTE así. Si en el texto "
    "aparece algo que suena parecido (por ejemplo 'clodo' o 'clod' → Claude, "
    "'chachapteo' o 'chat yipiti' → ChatGPT), reemplázalo por el nombre correcto: {}"
)

CLEAN_EXAMPLES = [
    ("eh bueno este quería decirte que mañana nos vemos a las a las cinco no perdón a las seis",
     "Quería decirte que mañana nos vemos a las seis."),
    ("o sea me puedes mandar el archivo que te pedí ayer",
     "¿Me puedes mandar el archivo que te pedí ayer?"),
    ("Lo uso para todo. O sea, me refiero a que... no sé, con clod o con chat yipiti.",
     "Lo uso para todo, con Claude o con ChatGPT."),
    ("Quiero una app para buscar clientes, o sea, para scrapear de Google Maps negocios.",
     "Quiero una app para buscar clientes, para scrapear negocios de Google Maps."),
]


FILLERS = {
    "eh", "em", "emm", "mm", "mmm", "este", "esto", "sea", "pues", "bueno", "tipo",
    "digamos", "como", "que", "ajá", "aja", "sé", "se", "no", "refiero", "me", "osea",
    "entonces", "vale", "ok", "okay", "perdon", "perdón", "y", "o", "a", "de", "la", "el", "lo", "en",
}


def _norm(word):
    import unicodedata
    w = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in w if c.isalnum())


def content_words(text):
    import re
    return [w for w in (_norm(x) for x in re.findall(r"\w+", text))
            if len(w) > 2 and w not in {_norm(f) for f in FILLERS}]


def lost_words(original, cleaned):
    """Palabras con contenido del original que no aparecen en el texto limpio."""
    kept = set(content_words(cleaned))
    vocab = {_norm(v) for v in load_vocab()}
    # Nombres del vocabulario que la IA corrigió ("clodo" → "Claude") explican
    # una palabra "perdida" cada uno.
    original_words = set(content_words(original))
    fixes = sum(1 for v in load_vocab()
                if _norm(v.split()[0]) in kept and _norm(v.split()[0]) not in original_words)
    lost = []
    for w in content_words(original):
        if w in kept or w in vocab:
            continue
        # Tolera correcciones de ortografía (p. ej. "vos" → "voz", "clodo" → "Claude").
        if any(_similar(w, k) for k in kept):
            continue
        lost.append(w)
    return lost[fixes:]


def _similar(a, b):
    import difflib
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.7


QUESTION_STARTS = (
    "qué", "cómo", "cuándo", "dónde", "adónde", "cuál", "cuáles", "quién", "quiénes",
    "cuánto", "cuánta", "cuántos", "cuántas", "por qué", "para qué",
    "a qué", "de qué", "en qué", "con qué", "a quién", "de quién", "con quién",
    "para quién", "a dónde", "de dónde", "por dónde", "hasta cuándo", "desde cuándo",
    "puedes", "podrías", "me puedes", "me podrías", "nos puedes", "es posible",
    "crees que", "te parece", "está bien si",
)
QUESTION_TAILS = ("¿verdad", "¿no", "¿sí", "verdad", "no crees", "cierto")


def fix_questions(text):
    """Pone ¿? a las oraciones que por su forma son preguntas.

    Whisper no escucha la entonación, así que solo se detectan preguntas que se
    notan en las palabras (qué, cómo, puedes..., ¿verdad?).
    """
    import re
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    out = []
    for sent in parts:
        core = sent.rstrip(".!?…").strip()
        if not core or sent.startswith("¿") or sent.endswith("?") or "¡" in sent:
            out.append(sent)
            continue
        low = core.lower()
        # Quita una muletilla o conector al inicio: "Y", "Oye,", "Entonces,", "Bueno,".
        lead = re.match(r"^((y|o|oye|entonces|bueno|pero|pues|ok|vale|y entonces),?\s+)", low)
        start = low[lead.end():] if lead else low
        if start.startswith(QUESTION_STARTS) or low.endswith(QUESTION_TAILS):
            if lead and "," in lead.group(0):  # "Entonces, ¿cómo...?"
                core = core[:lead.end()] + "¿" + core[lead.end():]
            else:
                core = "¿" + core
            out.append(core + "?")
        else:
            out.append(sent)
    return " ".join(out)


def has_fillers(text):
    import re
    low = " " + re.sub(r"[^\w\s]", " ", text.lower()) + " "
    fillers = (" eh ", " em ", " emm ", " mm ", " mmm ", " este ", " o sea ", " no sé ",
               " pues ", " bueno ", " tipo ", " digamos ", " como que ", " osea ",
               " me refiero ", " ajá ")
    if any(f in low for f in fillers):
        return True
    words = low.split()
    # Repeticiones accidentales: "a las a las"
    return any(words[i] == words[i + 2] and words[i + 1] == words[i + 3]
               for i in range(len(words) - 3))


class Cleaner:
    def __init__(self, get_cfg):
        self.get_cfg = get_cfg
        self.warned = False

    def _post(self, path, payload, timeout):
        import urllib.request
        url = self.get_cfg().get("ollama_url", "http://127.0.0.1:11434").rstrip("/") + path
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def ensure_running(self):
        """Si Ollama no está abierto, intenta abrirlo."""
        try:
            self._post("/api/version", None, 2)
            return True
        except Exception:
            pass
        if not IS_WINDOWS:
            return False
        import subprocess
        import shutil
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama")
        found = shutil.which("ollama")
        candidates = [(os.path.join(base, "ollama app.exe"), []),
                      (os.path.join(base, "ollama.exe"), ["serve"])]
        if found:
            candidates.append((found, ["serve"]))
        launched = False
        for path, args in candidates:
            if os.path.exists(path):
                try:
                    subprocess.Popen([path] + args, creationflags=0x08000000)  # sin ventana
                    launched = True
                    break
                except Exception:
                    log.exception("No pude abrir Ollama")
        if not launched:
            log.warning("Ollama no está instalado; la limpieza con IA no funcionará")
            return False
        for _ in range(20):
            time.sleep(1)
            try:
                self._post("/api/version", None, 2)
                return True
            except Exception:
                pass
        return False

    def ensure_model(self, notify=None):
        """Descarga el modelo de limpieza si todavía no está en Ollama."""
        name = self.get_cfg()["modelo_limpieza"]
        try:
            tags = self._post("/api/tags", None, 10).get("models", [])
            names = {m.get("name") for m in tags} | {m.get("model") for m in tags}
            if name in names or name + ":latest" in names:
                return
        except Exception:
            log.exception("No pude listar los modelos de Ollama")
            return
        log.info("Descargando modelo de limpieza %s", name)
        if notify:
            notify("Descargando el modelo de limpieza (solo esta vez, unos minutos)...")
        self._post("/api/pull", {"model": name, "stream": False}, 3600)
        log.info("Modelo de limpieza %s descargado", name)

    def warm_up(self, notify=None):
        """Carga el modelo en memoria para que la primera limpieza sea rápida."""
        try:
            if self.ensure_running():
                self.ensure_model(notify)
                self._post("/api/generate", {
                    "model": self.get_cfg()["modelo_limpieza"], "prompt": "", "keep_alive": -1,
                }, 120)
                log.info("Modelo de limpieza listo")
                return True
        except Exception:
            log.exception("No pude preparar el modelo de limpieza")
        return False

    def clean(self, text):
        cfg = self.get_cfg()
        system = CLEAN_SYSTEM
        vocab = load_vocab()
        if vocab:
            system += CLEAN_VOCAB.format(", ".join(vocab))
        messages = [{"role": "system", "content": system}]
        for raw, good in CLEAN_EXAMPLES:
            messages.append({"role": "user", "content": raw})
            messages.append({"role": "assistant", "content": good})
        messages.append({"role": "user", "content": text})
        timeout = 15 + len(text) / 20
        data = self._post("/api/chat", {
            "model": cfg["modelo_limpieza"],
            "messages": messages,
            "stream": False,
            "keep_alive": -1,
            "options": {"temperature": 0, "num_predict": int(len(text) / 2) + 64},
        }, timeout)
        out = (data.get("message", {}).get("content") or "").strip()
        out = out.strip('"“”«»').strip()
        # Red de seguridad: si la IA cambió demasiado el texto, usa el original.
        if not out or len(out) > len(text) * 1.4 + 20 or len(out) < len(text) * 0.3:
            log.info("Limpieza descartada (cambió demasiado): %r", out)
            return text
        lost = lost_words(text, out)
        if lost:
            log.info("Limpieza descartada (borró palabras %s): %r", lost, out)
            return text
        return out


# ----------------------------------------------------------------------------
# Grabación
# ----------------------------------------------------------------------------

class Recorder:
    """Graba el micrófono.

    Con siempre_listo=True el micrófono queda abierto y guarda el último medio
    segundo, para no perder la primera palabra si empiezas a hablar justo al
    presionar la tecla. (Windows mostrará el ícono de micrófono en uso.)
    """

    PREROLL_S = 0.5
    TAIL_S = 0.35

    def __init__(self):
        self.stream = None
        self.lock = threading.Lock()
        self.chunks = []
        self.preroll = []
        self.recording = False
        self.started_at = 0.0
        self.always_on = False

    def _callback(self, indata, frames, t, status):
        chunk = indata.copy()
        with self.lock:
            if self.recording:
                self.chunks.append(chunk)
            else:
                self.preroll.append(chunk)
                total = sum(len(c) for c in self.preroll)
                while self.preroll and total - len(self.preroll[0]) >= SAMPLE_RATE * self.PREROLL_S:
                    total -= len(self.preroll.pop(0))

    def _open(self):
        import sounddevice as sd
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32",
            blocksize=int(SAMPLE_RATE * 0.05), callback=self._callback,
        )
        self.stream.start()

    def _close(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    def set_always_on(self, enabled):
        self.always_on = enabled
        if enabled and self.stream is None:
            try:
                self._open()
            except Exception:
                log.exception("No pude dejar el micrófono listo")
        elif not enabled and not self.recording:
            self._close()

    def start(self):
        if self.stream is not None and not self.stream.active:
            self._close()  # p. ej. se desconectaron los audífonos
        with self.lock:
            self.chunks = list(self.preroll) if self.stream is not None else []
            self.preroll = []
            self.recording = True
        self.started_at = time.time()
        if self.stream is None:
            try:
                self._open()
            except Exception:
                with self.lock:
                    self.recording = False
                raise

    def snapshot(self):
        """Copia de lo grabado hasta ahora (sin detener la grabación)."""
        import numpy as np
        with self.lock:
            chunks = list(self.chunks)
        if not chunks:
            return None
        return np.concatenate(chunks, axis=0).flatten().astype("float32")

    def stop(self):
        import numpy as np
        duration = time.time() - self.started_at
        time.sleep(self.TAIL_S)  # la última sílaba suele llegar justo al soltar
        with self.lock:
            self.recording = False
            chunks, self.chunks = self.chunks, []
        if not self.always_on:
            self._close()
        if not chunks:
            return None, duration
        audio = np.concatenate(chunks, axis=0).flatten().astype("float32")
        return audio, duration


# ----------------------------------------------------------------------------
# Pegar texto
# ----------------------------------------------------------------------------

def paste_text(text, keyboard_controller):
    import pyperclip
    from pynput.keyboard import Key

    try:
        previous = pyperclip.paste()
    except Exception:
        previous = None

    pyperclip.copy(text)
    time.sleep(0.05)
    # Asegura que ningún modificador quede "pegado" antes de Ctrl+V.
    for k in (Key.ctrl_r, Key.alt_r, Key.alt_gr, Key.shift, Key.alt_l):
        try:
            keyboard_controller.release(k)
        except Exception:
            pass
    with keyboard_controller.pressed(Key.ctrl):
        keyboard_controller.press("v")
        keyboard_controller.release("v")
    time.sleep(1.0)  # las apps web (como Claude) leen el portapapeles con algo de retraso
    if previous is not None:
        try:
            pyperclip.copy(previous)
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Ícono de la bandeja
# ----------------------------------------------------------------------------

COLORS = {
    "cargando": (150, 150, 150),
    "listo": (76, 175, 80),
    "grabando": (229, 57, 53),
    "transcribiendo": (255, 179, 0),
    "error": (120, 60, 60),
}


def make_icon(state):
    from PIL import Image, ImageDraw
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = COLORS.get(state, COLORS["listo"])
    d.ellipse((2, 2, size - 2, size - 2), fill=color + (255,))
    # Micrófono blanco
    w = (255, 255, 255, 255)
    d.rounded_rectangle((24, 12, 40, 38), radius=8, fill=w)
    d.arc((17, 22, 47, 46), start=0, end=180, fill=w, width=4)
    d.line((32, 46, 32, 53), fill=w, width=4)
    d.line((24, 53, 40, 53), fill=w, width=4)
    return img


# ----------------------------------------------------------------------------
# Aplicación
# ----------------------------------------------------------------------------

class App:
    def __init__(self):
        from pynput import keyboard
        self.kb = keyboard
        self.cfg = load_config()
        self.transcriber = Transcriber()
        self.cleaner = Cleaner(lambda: self.cfg)
        self.recorder = Recorder()
        self.controller = keyboard.Controller()
        self.state = "cargando"
        self.recording = False
        self.busy = False
        self.parts = []
        self.committed = 0
        self.stream_thread = None
        self.icon = None
        self.listener = None

    # --- tecla ---
    def target_key(self):
        name = self.cfg.get("tecla", "ctrl_r")
        if hasattr(self.kb.Key, name):
            return getattr(self.kb.Key, name)
        return self.kb.KeyCode.from_char(name)

    def matches(self, key):
        target = self.target_key()
        if key == target:
            return True
        # AltGr en teclados en español a veces llega como alt_gr.
        if target == self.kb.Key.alt_r and key == getattr(self.kb.Key, "alt_gr", None):
            return True
        return False

    def on_press(self, key):
        if not self.matches(key) or self.recording:
            return
        if self.state != "listo" or self.busy:
            if self.state == "cargando":
                self.notify("Todavía estoy cargando el modelo, espera unos segundos.")
            return
        try:
            self.recorder.start()
            self.recording = True
            self.parts = []
            self.committed = 0
            self.stream_thread = threading.Thread(target=self._stream_worker, daemon=True)
            self.stream_thread.start()
            self.set_state("grabando")
            if self.cfg.get("sonidos", True):
                beep(880, 60)
        except Exception as e:
            log.exception("No se pudo abrir el micrófono")
            self.notify(f"No pude usar el micrófono: {e}")

    def on_release(self, key):
        if not self.matches(key) or not self.recording:
            return
        self.recording = False
        self.busy = True
        if self.cfg.get("sonidos", True):
            beep(600, 60)
        # Se termina de grabar en otro hilo para no bloquear el teclado.
        threading.Thread(target=self._finish, daemon=True).start()

    # --- transcripción mientras hablas ---
    STREAM_MIN_S = 4.0     # transcribe por partes cuando hay al menos 4 s nuevos
    PAUSE_S = 0.3          # ...y una pausa de 0.3 s donde cortar

    def _transcribe_part(self, audio):
        previous = " ".join(self.parts)
        return self.transcriber.transcribe(
            audio, self.cfg.get("idioma", "es"), self.cfg.get("pista", ""),
            load_vocab(), previous=previous,
        )

    def _find_pause(self, audio, start):
        """Busca, de atrás hacia adelante, un silencio donde cortar."""
        import numpy as np
        win = int(SAMPLE_RATE * self.PAUSE_S)
        seg = audio[start:]
        if len(seg) < win * 4:
            return None
        level = float(np.sqrt(np.mean(seg ** 2))) or 1e-6
        limit = max(0.004, level * 0.25)
        step = int(SAMPLE_RATE * 0.05)
        earliest = start + int(SAMPLE_RATE * 2.0)
        i = len(audio) - win - int(SAMPLE_RATE * 0.2)
        while i >= earliest:
            if float(np.sqrt(np.mean(audio[i:i + win] ** 2))) < limit:
                return i + win // 2
            i -= step
        return None

    def _stream_worker(self):
        while self.recording:
            time.sleep(0.5)
            if not self.recording:
                break
            audio = self.recorder.snapshot()
            if audio is None or len(audio) - self.committed < SAMPLE_RATE * self.STREAM_MIN_S:
                continue
            cut = self._find_pause(audio, self.committed)
            if cut is None:
                continue
            try:
                t0 = time.time()
                text = self._transcribe_part(audio[self.committed:cut])
                log.info("Parte de %.1fs transcrita en %.1fs: %r",
                         (cut - self.committed) / SAMPLE_RATE, time.time() - t0, text)
                if text:
                    self.parts.append(text)
                self.committed = cut
            except Exception:
                log.exception("Error transcribiendo una parte")
                break

    def _finish(self):
        try:
            audio, duration = self.recorder.stop()
        except Exception:
            log.exception("Error al detener la grabación")
            audio, duration = None, 0
        thread = getattr(self, "stream_thread", None)
        if thread is not None:
            thread.join()
        if audio is None or duration < 0.35:
            self.busy = False
            self.set_state("listo")
            return
        self.set_state("transcribiendo")
        self._process(audio)

    def _process(self, audio):
        try:
            t0 = time.time()
            rest = audio[self.committed:]
            if len(rest) > SAMPLE_RATE * 0.3:
                tail = self._transcribe_part(rest)
                if tail:
                    self.parts.append(tail)
            text = " ".join(p.strip() for p in self.parts if p.strip())
            log.info("Transcrito %.1fs de audio (%d partes); al soltar tardó %.1fs: %r",
                     len(audio) / SAMPLE_RATE, len(self.parts), time.time() - t0, text)
            if text and self.cfg.get("limpieza", True):
                if has_fillers(text):
                    text = self._clean(text)
                else:
                    log.info("Sin muletillas: no hace falta limpiar")
            if text:
                text = fix_questions(text)
            if text:
                paste_text(text + " ", self.controller)
        except Exception as e:
            log.exception("Error al transcribir")
            self.notify(f"Error al transcribir: {e}")
        finally:
            self.busy = False
            self.set_state("listo")

    def _clean(self, text):
        try:
            t0 = time.time()
            cleaned = self.cleaner.clean(text)
            log.info("Limpio en %.1fs: %r", time.time() - t0, cleaned)
            return cleaned
        except Exception as e:
            log.warning("Limpieza falló, pego el texto sin limpiar: %s", e)
            if not self.cleaner.warned:
                self.cleaner.warned = True
                self.notify("La limpieza con IA no respondió; pegué el texto tal cual. "
                            "Revisa que Ollama esté abierto.")
            threading.Thread(target=self.cleaner.ensure_running, daemon=True).start()
            return text

    # --- modelo ---
    def load_model_async(self, name):
        self.set_state("cargando")

        def _load():
            try:
                first_time = not os.path.isdir(os.path.join(
                    MODELS_DIR, f"models--Systran--faster-whisper-{name}")) and not os.path.isdir(
                    os.path.join(MODELS_DIR, f"models--mobiuslabsgmbh--faster-whisper-{name}"))
                if first_time:
                    self.notify("Descargando el modelo de voz (solo la primera vez). Puede tardar unos minutos.")
                self.transcriber.load(name)
                self.set_state("listo")
                self.notify(f"Listo. Mantén {self.hotkey_label()} y habla.")
            except Exception as e:
                log.exception("No se pudo cargar el modelo")
                self.set_state("error")
                self.notify(f"No pude cargar el modelo de voz: {e}")

        threading.Thread(target=_load, daemon=True).start()

    # --- bandeja ---
    def hotkey_label(self):
        k = self.cfg.get("tecla")
        return dict(HOTKEY_CHOICES).get(k, k)

    def tooltip(self):
        labels = {
            "cargando": "cargando modelo…",
            "listo": f"listo · mantén {self.hotkey_label()}",
            "grabando": "escuchando…",
            "transcribiendo": "escribiendo…",
            "error": "error (revisa el registro)",
        }
        return f"{APP_NAME}: {labels.get(self.state, self.state)}"

    def set_state(self, state):
        self.state = state
        if self.icon is not None:
            try:
                self.icon.icon = make_icon(state)
                self.icon.title = self.tooltip()
            except Exception:
                pass

    def notify(self, text):
        log.info("Aviso: %s", text)
        if self.icon is not None:
            try:
                self.icon.notify(text, APP_NAME)
            except Exception:
                pass

    def _set(self, key, value, reload_model=False):
        def action(icon, item):
            self.cfg[key] = value
            save_config(self.cfg)
            if reload_model:
                self.load_model_async(value)
            else:
                self.set_state(self.state)
                if key == "tecla":
                    self.notify(f"Ahora dicta manteniendo {self.hotkey_label()}.")
        return action

    def _is(self, key, value):
        return lambda item: self.cfg.get(key) == value

    def build_menu(self):
        from pystray import Menu, MenuItem as Item

        def set_cleanup(model):
            def action(icon, item):
                if model is None:
                    self.cfg["limpieza"] = False
                else:
                    self.cfg["limpieza"] = True
                    self.cfg["modelo_limpieza"] = model
                    self.cleaner.warned = False
                    threading.Thread(target=self.cleaner.warm_up, args=(self.notify,),
                                     daemon=True).start()
                save_config(self.cfg)
            return action

        def cleanup_is(model):
            if model is None:
                return lambda i: not self.cfg.get("limpieza", True)
            return lambda i: (self.cfg.get("limpieza", True)
                              and self.cfg.get("modelo_limpieza") == model)

        def toggle_mic(icon, item):
            self.cfg["microfono_listo"] = not self.cfg.get("microfono_listo", True)
            save_config(self.cfg)
            self.recorder.set_always_on(self.cfg["microfono_listo"])

        def toggle_sounds(icon, item):
            self.cfg["sonidos"] = not self.cfg.get("sonidos", True)
            save_config(self.cfg)

        def toggle_autostart(icon, item):
            set_autostart(not autostart_enabled())

        def edit_vocab(icon, item):
            load_vocab()  # lo crea si no existe
            if IS_WINDOWS:
                import subprocess
                subprocess.Popen(["notepad.exe", VOCAB_PATH])

        def open_folder(icon, item):
            if IS_WINDOWS:
                os.startfile(APP_DIR)

        def quit_app(icon, item):
            if self.listener:
                self.listener.stop()
            icon.stop()

        return Menu(
            Item(lambda i: self.tooltip(), None, enabled=False),
            Menu.SEPARATOR,
            Item("Tecla para dictar", Menu(*[
                Item(label, self._set("tecla", key), checked=self._is("tecla", key), radio=True)
                for key, label in HOTKEY_CHOICES
            ])),
            Item("Idioma", Menu(*[
                Item(label, self._set("idioma", key), checked=self._is("idioma", key), radio=True)
                for key, label in LANG_CHOICES
            ])),
            Item("Calidad", Menu(*[
                Item(label, self._set("modelo", key, reload_model=True),
                     checked=self._is("modelo", key), radio=True)
                for key, label in MODEL_CHOICES
            ])),
            Item("Limpieza con IA (quita muletillas)", Menu(
                Item("Desactivada (lo más rápido)", set_cleanup(None),
                     checked=cleanup_is(None), radio=True),
                *[Item(label, set_cleanup(key), checked=cleanup_is(key), radio=True)
                  for key, label in CLEAN_CHOICES]
            )),
            Item("Micrófono siempre listo (no corta la primera palabra)", toggle_mic,
                 checked=lambda i: self.cfg.get("microfono_listo", True)),
            Item("Sonidos", toggle_sounds, checked=lambda i: self.cfg.get("sonidos", True)),
            Item("Abrir al encender Windows", toggle_autostart,
                 checked=lambda i: autostart_enabled()),
            Item("Editar mi vocabulario (nombres y palabras)", edit_vocab),
            Item("Abrir carpeta de Susurro", open_folder),
            Menu.SEPARATOR,
            Item("Salir", quit_app),
        )

    def run(self):
        import pystray
        self.icon = pystray.Icon(APP_NAME, make_icon("cargando"), self.tooltip(), self.build_menu())
        self.listener = self.kb.Listener(on_press=self.on_press, on_release=self.on_release)
        self.listener.start()

        def setup(icon):
            icon.visible = True
            self.load_model_async(self.cfg.get("modelo", "small"))
            self.recorder.set_always_on(self.cfg.get("microfono_listo", True))
            if self.cfg.get("limpieza", True):
                threading.Thread(target=self.cleaner.warm_up, args=(self.notify,),
                                 daemon=True).start()

        self.icon.run(setup=setup)


def main():
    if "--crear-icono" in sys.argv:
        make_icon("listo").save(os.path.join(APP_DIR, "susurro.ico"),
                                sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
        return
    if "--descargar-modelo" in sys.argv:
        # Usado por el instalador para dejar el modelo listo.
        cfg = load_config()
        print(f"Descargando el modelo de voz '{cfg['modelo']}'...")
        Transcriber().load(cfg["modelo"])
        print("Modelo listo.")
        return
    if not single_instance():
        message_box("Susurro ya está abierto. Búscalo en la bandeja (junto al reloj).")
        return
    try:
        App().run()
    except Exception as e:
        log.exception("Error fatal")
        message_box(f"Susurro se cerró por un error:\n{e}\n\nRegistro: {LOG_PATH}")


if __name__ == "__main__":
    main()
