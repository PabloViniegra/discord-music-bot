"""Personalized bot messages with personality.

This module contains all user-facing messages for the bot,
giving it a friendly and energetic personality.
"""

from __future__ import annotations

import random

# Bot personality: Energetic, friendly music lover

# Success messages
CONNECTED_VOICE = [
    "¡Dale! 🎵 Ya estoy en el canal, ¿qué ponemos?",
    "¡Conectado! 🎧 Prepárate para las mejores canciones",
    "¡Aquí estoy! 🔊 Lista la fiesta musical",
    "¡Entrando! 🎶 ¿Qué tal si subimos el volumen?",
]

NOW_PLAYING = [
    "¡Ahora suena! 🎵",
    "¡Reproduciendo! 🎶",
    "¡A disfrutar! 🎧",
    "¡Temazo! 🔥",
    "¡Buena elección! ✨",
]

PAUSED = [
    "⏸️ En pausa... ¿todo bien?",
    "⏸️ Música pausada. ¡Vuelvo enseguida!",
    "⏸️ Hacemos una pausa, ¿café?",
    "⏸️ Congelado temporalmente 🧊",
]

RESUMED = [
    "▶️ ¡Seguimos! La música no para",
    "▶️ ¡De vuelta! Continuamos con el ritmo",
    "▶️ ¡Dale play! Volvemos a la acción",
    "▶️ ¡Retomamos! Que siga la fiesta",
]

SKIPPED = [
    "⏭️ ¡Next! Vamos con la siguiente",
    "⏭️ ¡Saltamos! A por otra canción",
    "⏭️ ¡Siguiente! Cambiamos de rollo",
    "⏭️ ¡Skip! Probemos con otra",
]

STOPPED = [
    "⏹️ ¡Pausa musical! La cola está limpia",
    "⏹️ ¡Fin del concierto! Cola eliminada",
    "⏹️ ¡Stop! Todo limpio y listo",
    "⏹️ ¡Paramos! Cola reseteada",
]

QUEUE_EMPTY = [
    "📪 La cola está vacía... ¡pon algo!",
    "📪 No hay canciones en espera",
    "📪 Cola limpia. ¿Añadimos música?",
    "📪 Silencio... la cola está vacía",
]

ADDED_TO_QUEUE = [
    "✅ ¡Añadida a la cola!",
    "✅ ¡En la lista! Espera tu turno",
    "✅ ¡Guardada! Sonará pronto",
    "✅ ¡Apuntada! Va después",
]

DISCONNECTED = [
    "👋 ¡Hasta luego! Me voy del canal",
    "👋 ¡Nos vemos! Saliendo del voice",
    "👋 ¡Chao! Desconectando...",
    "👋 ¡Adiós! Vuelvo cuando me necesites",
]

SHUFFLE_DONE = [
    "🔀 ¡Cola mezclada! Sorpresa musical activada",
    "🔀 ¡Shuffle! Orden aleatorio activado",
    "🔀 ¡Mezclado! Nunca sabrás qué viene después",
    "🔀 ¡Modo shuffle ON! Improvisemos",
]

LOOP_ENABLED = [
    "🔁 ¡Loop activado! Esta canción se repetirá",
    "🔁 ¡Repetir ON! La ponemos otra vez",
    "🔁 ¡Bucle activado! Una y otra vez...",
    "🔁 ¡En loop! Esto no termina",
]

LOOP_DISABLED = [
    "🔁 ¡Loop desactivado! Continuamos normalmente",
    "🔁 ¡Repetir OFF! Seguimos con la cola",
    "🔁 ¡Bucle desactivado! Variedad musical",
    "🔁 ¡Sin loop! Probemos otras canciones",
]

QUEUE_CLEARED = [
    "🗑️ ¡Cola limpiada! Empezamos de cero",
    "🗑️ ¡Todo borrado! Lista vacía",
    "🗑️ ¡Limpieza completa! Cola reseteada",
    "🗑️ ¡Eliminado todo! Fresh start",
]

SONG_REMOVED = [
    "🗑️ ¡Canción eliminada de la cola!",
    "🗑️ ¡Borrada! Una menos en la lista",
    "🗑️ ¡Eliminada! Ya no sonará",
    "🗑️ ¡Fuera! Canción removida",
]

# Error messages
ERROR_NOT_IN_VOICE = [
    "❌ ¡Eh! Tienes que estar en un canal de voz",
    "❌ ¡Oye! Únete a un voice channel primero",
    "❌ ¡Para! Entra a un canal de voz antes",
    "❌ ¡Espera! No estás en ningún canal de voz",
]

ERROR_BOT_NOT_IN_VOICE = [
    "❌ No estoy en ningún canal de voz",
    "❌ ¡Ups! No estoy conectado a voice",
    "❌ Primero conéctame con !play",
    "❌ No estoy en un canal todavía",
]

ERROR_DIFFERENT_CHANNEL = [
    "❌ ¡Eh! Estoy en otro canal de voz",
    "❌ Ya estoy ocupado en otro voice channel",
    "❌ Ven al canal donde estoy o espera a que termine",
    "❌ Estoy en otro canal, no puedo estar en dos a la vez",
]

ERROR_NOTHING_PLAYING = [
    "❌ No hay nada sonando ahora mismo",
    "❌ Silencio total... no estoy reproduciendo nada",
    "❌ No hay música activa",
    "❌ La playlist está en silencio",
]

ERROR_ALREADY_PAUSED = [
    "❌ Ya está en pausa, ¡relájate!",
    "❌ La música ya estaba pausada",
    "❌ Ya estamos en pausa, no insistas",
    "❌ Doble pausa no existe 😅",
]

ERROR_NOT_PAUSED = [
    "❌ La música no está pausada",
    "❌ ¡Ya está sonando! No hay nada que resumir",
    "❌ Está activa, no necesita resume",
    "❌ No está en pausa, tranqui",
]

ERROR_VIDEO_NOT_FOUND = [
    "❌ No encontré ese video... ¿seguro del nombre?",
    "❌ ¡Ups! No encuentro esa canción en YouTube",
    "❌ Nada encontrado. Prueba con otro término",
    "❌ Error 404: Canción no encontrada 🤷",
]

ERROR_QUEUE_EMPTY = [
    "❌ La cola está vacía, no hay nada que hacer",
    "❌ No hay canciones en la lista todavía",
    "❌ Cola vacía. Añade canciones con !play",
    "❌ Silencio... añade música primero",
]

ERROR_INVALID_INDEX = [
    "❌ Ese número no existe en la cola",
    "❌ ¡Fuera de rango! Elige un número válido",
    "❌ No hay canción en esa posición",
    "❌ Índice inválido. Revisa con !queue",
]

ERROR_UNEXPECTED = [
    "❌ ¡Uy! Algo salió mal... culpa mía 😅",
    "❌ Error inesperado. Lo siento, intentémoslo otra vez",
    "❌ ¡Ups! Hubo un problema técnico",
    "❌ Algo se rompió... pero lo arreglaremos",
]

ERROR_INVALID_SPEED = [
    "❌ Velocidad inválida. Usa un número entre 0.25 y 2.0",
    "❌ ¡Eso es demasiado! Valores: 0.25 - 2.0",
    "❌ Fuera de rango. Velocidad: 0.25x a 2.0x",
    "❌ No puedo hacer eso. Rango: 0.25 - 2.0",
]

ERROR_INVALID_VOLUME = [
    "❌ Volumen inválido. Usa un número entre 0 y 200",
    "❌ ¡Eso es mucho/poco! Valores: 0-200",
    "❌ Fuera de rango. Volumen: 0 a 200",
    "❌ No puedo ajustarlo así. Rango: 0-200",
]

ERROR_VOICE_E2EE_REQUIRED = [
    "❌ No puedo entrar a ese canal: Discord exige E2EE/DAVE y este bot aún no lo soporta.",
    "❌ Conexión de voz rechazada: el canal requiere cifrado E2EE/DAVE.",
    "❌ No se pudo conectar al voice: Discord pide protocolo E2EE/DAVE.",
    "❌ Ese canal usa E2EE/DAVE obligatorio. Necesito soporte de voz actualizado.",
]

SPEED_CHANGED = [
    "⚡ ¡Velocidad cambiada a {speed}x! Reiniciando canción...",
    "⚡ ¡Ahora a {speed}x! Preparando reproducción...",
    "⚡ ¡Modo {speed}x activado! Comenzando de nuevo...",
    "⚡ ¡Velocidad ajustada a {speed}x! Reseteando...",
]

VOLUME_CHANGED = [
    "🔊 ¡Volumen ajustado a {volume}%!",
    "🔊 ¡Ahora al {volume}%! Que suene bien",
    "🔊 ¡Volumen en {volume}%! Perfecto",
    "🔊 ¡Nivel {volume}%! Listo",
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
