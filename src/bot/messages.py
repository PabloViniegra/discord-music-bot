"""User-facing Spanish messages for the bot."""

from __future__ import annotations

import random

# Success messages
CONNECTED_VOICE = ["Ya estoy por aquí shavalezz, ¿qué ponemos?"]

NOW_PLAYING = [
    "Ahora suena",
    "Aquí va pucho inuchil",
]

PAUSED = [
    "Música en pausa.",
    "Pausado gilipollas.",
]

RESUMED = [
    "Seguimos donde lo dejamos.",
    "¿Por dónde íbamos? Ah sí, seguimos.",
]

SKIPPED = [
    "Pasamos a la siguiente.",
    "Siguiente, vaya puta mugre.",
]

STOPPED = [
    "Paro que tengo que mear.",
    "Paramos aquí. La cola está vacía.",
]

QUEUE_EMPTY = [
    "La cola está vacía, como el cerebro de Marina Yers.",
    "No hay canciones en espera.",
    "La cola está vacía. Añade una canción con `!play`.",
    "No queda nada en la cola pintamonas.",
]

ADDED_TO_QUEUE = [
    "Añadida a la cola shavalezz.",
    "En la lista de espera",
]

DISCONNECTED = [
    "Deportado del canal de voz. Hasta luego.",
    "Me salgo del canal. ¡Hasta luego!",
]

SHUFFLE_DONE = [
    "He mezclado la cola.",
    "Las canciones en espera tienen un nuevo orden.",
]

LOOP_ENABLED = "Bucle activado. La canción se repetirá hasta que lo desactives."

LOOP_DISABLED = "Bucle desactivado."

QUEUE_CLEARED = "He vaciado la cola."

SONG_REMOVED = "He quitado de la cola"

# Error messages
ERROR_NO_LAST_PLAYED = "Aquí aún no ha sonado ninguna canción. Pon una con `!play`."

ERROR_NOT_IN_VOICE = [
    "Únete primero a un canal de voz.",
    "Entra en un canal de voz y vuelve a probar.",
]

ERROR_BOT_NOT_IN_VOICE = "No estoy en ningún canal de voz. Usa `!play` para que entre."

ERROR_DIFFERENT_CHANNEL = (
    "Estoy en otro canal de voz. Únete a ese canal para usar el comando."
)

ERROR_NOTHING_PLAYING = [
    "No hay nada sonando ahora mismo.",
    "Ahora mismo no suena ninguna canción.",
]

ERROR_ALREADY_PAUSED = "La música ya está en pausa."

ERROR_NOT_PAUSED = "No hay ninguna canción pausada."

ERROR_VIDEO_NOT_FOUND = [
    "No encontré ese vídeo en YouTube. Revisa el nombre o el enlace.",
    "No encontré la canción. Prueba con otro nombre o con el enlace de YouTube.",
]

ERROR_AUDIO_UNAVAILABLE = (
    "No pude obtener el audio de YouTube. Prueba con otro vídeo o inténtalo más tarde."
)

ERROR_QUEUE_EMPTY = "No hay canciones en la cola. Puedes añadir una con `!play`."

ERROR_QUEUE_FULL = "La cola está llena. Espera a que termine alguna canción."

ERROR_INVALID_INDEX = (
    "No hay ninguna canción en esa posición. Consulta la lista con `!queue`."
)

ERROR_UNEXPECTED = "Algo ha fallado. Vuelve a intentarlo en un momento."

ERROR_INVALID_SPEED = "Elige una velocidad entre 0.25 y 2.0."

ERROR_INVALID_VOLUME = "Elige un volumen entre 0 y 200."

ERROR_VOICE_E2EE_REQUIRED = (
    "No puedo entrar en ese canal porque Discord exige el cifrado de voz E2EE/DAVE."
)

SPEED_CHANGED = "La canción volverá a empezar a {speed}x."

VOLUME_CHANGED = "Volumen en {volume}%."


def get_random(message_list: list[str]) -> str:
    """Get a random message from a list.

    Args:
        message_list: List of message variations

    Returns:
        Random message from the list
    """
    return random.choice(message_list)


def format_message(template: str, **kwargs: str | int | float) -> str:
    """Format a message template with variables.

    Args:
        template: Message template with {placeholders}
        **kwargs: Values to replace in template

    Returns:
        Formatted message
    """
    return template.format(**kwargs)
