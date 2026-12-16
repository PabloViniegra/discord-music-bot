"""User-facing Spanish messages for the bot."""

from __future__ import annotations

import random

# Success messages
CONNECTED_VOICE = [
    "Ya estoy en el canal, ¿qué ponemos?",
    "Conectado. Dime qué canción quieres escuchar.",
    "Aquí estoy, listo para poner música.",
    "Entrando al canal de voz.",
]

NOW_PLAYING = [
    "Ahora suena",
    "Reproduciendo",
    "En reproducción",
    "Sonando ahora",
]

PAUSED = [
    "Música en pausa.",
    "Pausado.",
    "Hacemos una pausa.",
    "Reproducción pausada.",
]

RESUMED = [
    "Seguimos con la reproducción.",
    "Reanudando la música.",
    "De vuelta al ritmo.",
    "Reproducción reanudada.",
]

SKIPPED = [
    "Saltando a la siguiente canción.",
    "Pasamos a la siguiente.",
    "Canción saltada.",
    "Vamos con la siguiente.",
]

STOPPED = [
    "Reproducción detenida y cola limpia.",
    "Música detenida y lista vaciada.",
    "Todo detenido y cola reseteada.",
    "Paramos aquí. La cola quedó vacía.",
]

QUEUE_EMPTY = [
    "La cola está vacía.",
    "No hay canciones en espera.",
    "Cola vacía. Añade algo con !play.",
    "No queda nada en la cola.",
]

ADDED_TO_QUEUE = [
    "Añadida a la cola",
    "En la lista de espera",
    "Guardada en la cola",
    "Apuntada para después",
]

DISCONNECTED = [
    "Hasta luego, salgo del canal.",
    "Nos vemos, desconectando del canal de voz.",
    "Chao, me desconecto.",
    "Adiós, avisa cuando quieras más música.",
]

SHUFFLE_DONE = [
    "Cola mezclada.",
    "Orden aleatorio activado.",
    "Cola barajada.",
    "Lista mezclada al azar.",
]

LOOP_ENABLED = [
    "Loop activado. Esta canción se repetirá.",
    "Modo repetir activado.",
    "Bucle activado para la canción actual.",
    "Repetición activada.",
]

LOOP_DISABLED = [
    "Loop desactivado. Seguimos con la cola.",
    "Modo repetir desactivado.",
    "Bucle desactivado.",
    "Repetición desactivada.",
]

QUEUE_CLEARED = [
    "Cola limpiada.",
    "Lista vaciada.",
    "Todas las canciones eliminadas de la cola.",
    "Cola reseteada.",
]

SONG_REMOVED = [
    "Canción eliminada de la cola:",
    "Eliminada de la lista:",
    "Quitada de la cola:",
    "Canción removida:",
]

# Error messages
ERROR_NOT_IN_VOICE = [
    "Tienes que estar en un canal de voz.",
    "Únete primero a un canal de voz.",
    "Entra a un canal de voz antes de usar este comando.",
    "No estás en ningún canal de voz.",
]

ERROR_BOT_NOT_IN_VOICE = [
    "No estoy en ningún canal de voz.",
    "No estoy conectado a voz.",
    "Primero conéctame con !play.",
    "Todavía no estoy en un canal de voz.",
]

ERROR_DIFFERENT_CHANNEL = [
    "Estoy en otro canal de voz.",
    "Ya estoy conectado en otro canal.",
    "Ven al canal donde estoy o espera a que termine.",
    "No puedo estar en dos canales de voz a la vez.",
]

ERROR_NOTHING_PLAYING = [
    "No hay nada sonando ahora mismo.",
    "No estoy reproduciendo nada.",
    "No hay música activa en este momento.",
    "La reproducción está parada.",
]

ERROR_ALREADY_PAUSED = [
    "La música ya está en pausa.",
    "Ya estaba pausada.",
    "La reproducción ya se encuentra en pausa.",
    "Ya está pausado.",
]

ERROR_NOT_PAUSED = [
    "La música no está pausada.",
    "Ya está sonando, no hace falta reanudar.",
    "La reproducción está activa, no está en pausa.",
    "No hay ninguna canción pausada.",
]

ERROR_VIDEO_NOT_FOUND = [
    "No encontré ese video. Revisa el nombre o enlace.",
    "No encuentro esa canción en YouTube.",
    "Sin resultados. Prueba con otro término.",
    "Canción no encontrada.",
]

ERROR_AUDIO_UNAVAILABLE = [
    "No pude sacar el audio de esa canción. Prueba otra vez en un rato.",
    "YouTube no deja reproducir ese video ahora mismo. Prueba con otro.",
    "No consigo el audio de ese video. Inténtalo más tarde.",
    "No se pudo obtener el audio desde YouTube.",
]

ERROR_QUEUE_EMPTY = [
    "La cola está vacía, no hay nada que hacer.",
    "Todavía no hay canciones en la lista.",
    "Cola vacía. Añade canciones con !play.",
    "No hay música en la cola.",
]

ERROR_INVALID_INDEX = [
    "Ese número no existe en la cola.",
    "Fuera de rango. Elige un número válido.",
    "No hay canción en esa posición.",
    "Índice inválido. Revisa la lista con !queue.",
]

ERROR_UNEXPECTED = [
    "Algo salió mal al procesar el comando.",
    "Error inesperado. Inténtalo de nuevo.",
    "Hubo un problema técnico al ejecutar la acción.",
    "Ocurrió un error inesperado.",
]

ERROR_INVALID_SPEED = [
    "Velocidad inválida. Usa un número entre 0.25 y 2.0.",
    "Valor fuera de rango. La velocidad debe estar entre 0.25 y 2.0.",
    "Velocidad fuera de rango (0.25x a 2.0x).",
    "Usa un valor de velocidad entre 0.25 y 2.0.",
]

ERROR_INVALID_VOLUME = [
    "Volumen inválido. Usa un número entre 0 y 200.",
    "Valor fuera de rango. El volumen debe estar entre 0 y 200.",
    "Volumen fuera de rango (0 a 200).",
    "Usa un volumen entre 0 y 200.",
]

ERROR_VOICE_E2EE_REQUIRED = [
    "No puedo entrar a ese canal: Discord exige E2EE/DAVE y este bot no tiene soporte activo.",
    "Conexión de voz rechazada: el canal requiere cifrado E2EE/DAVE.",
    "No se pudo conectar a voz: Discord exige el protocolo E2EE/DAVE.",
    "Ese canal usa E2EE/DAVE obligatorio y requiere soporte de voz actualizado.",
]

SPEED_CHANGED = [
    "Velocidad cambiada a {speed}x. Reiniciando canción...",
    "Velocidad ajustada a {speed}x. Reiniciando reproducción...",
    "Velocidad en {speed}x. Volviendo a empezar la canción...",
    "Modo {speed}x activado. Reiniciando canción...",
]

VOLUME_CHANGED = [
    "Volumen ajustado a {volume}%.",
    "Volumen en {volume}%.",
    "Nivel de volumen cambiado a {volume}%.",
    "Volumen configurado al {volume}%.",
]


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
