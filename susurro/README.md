# Susurro

Dictado por voz **gratis, local y privado** para Windows. Mantén una tecla, habla, suelta: el texto aparece donde esté tu cursor, en cualquier aplicación.

- Transcripción con [Whisper](https://github.com/openai/whisper) en tu computadora ([faster-whisper](https://github.com/SYSTRAN/faster-whisper)), sin enviar audio a internet.
- Limpieza opcional con IA local ([Ollama](https://ollama.com) + Qwen 2.5): quita muletillas ("eh", "o sea", "no sé"), corrige ortografía y puntuación.
- Vocabulario personal para que escriba bien nombres como Claude o ChatGPT.
- Vive en la bandeja del sistema (junto al reloj).

## Instalar

1. Descarga este repositorio (botón verde **Code › Download ZIP**), descomprímelo y entra a la carpeta `susurro`.
2. Doble clic en **INSTALAR.bat**. Si Windows dice "Windows protegió tu PC": **Más información › Ejecutar de todas formas**.
3. Espera a que diga "¡Listo!". La primera vez descarga unos 2 GB (Python, el modelo de voz, Ollama y el modelo de limpieza).

No necesita permisos de administrador.

## Usar

- Pon el cursor donde quieras escribir.
- **Mantén presionada la tecla Ctrl derecha**, habla y suéltala.
- El ícono del micrófono cambia de color: gris = cargando, verde = listo, rojo = escuchando, amarillo = escribiendo.
- Clic derecho en el ícono para cambiar la tecla, el idioma, la calidad, la limpieza con IA o editar tu vocabulario.

## Desinstalar

Doble clic en **DESINSTALAR.bat**.

## Detalles técnicos

| | |
|---|---|
| App | `app/susurro.pyw` (Python 3.12: pynput, sounddevice, pystray, faster-whisper) |
| Instalador | `instalador/instalar.ps1` (instala Python por usuario, crea un venv en `%LOCALAPPDATA%\Susurro`, instala Ollama con winget) |
| Configuración | `%LOCALAPPDATA%\Susurro\config.json` y `vocabulario.txt` |
| Registro | `%LOCALAPPDATA%\Susurro\susurro.log` |

Modelos por defecto: Whisper `small` (CPU, int8) y `qwen2.5:1.5b` para la limpieza. Se pueden cambiar desde el menú.
