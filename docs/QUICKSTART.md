# Quick Start Guide

Guía rápida para poner en marcha el bot de música de Discord en 5 minutos.

## Requisitos Previos

1. **Python 3.11+** instalado
2. **FFmpeg** instalado y en el PATH
3. **Token de Discord Bot**

## Paso 1: Verificar FFmpeg

```bash
ffmpeg -version
```

Si no está instalado:
- **Windows**: Descarga desde [ffmpeg.org](https://ffmpeg.org/download.html) y añade al PATH
- **Linux**: `sudo apt install ffmpeg`
- **macOS**: `brew install ffmpeg`

## Paso 2: Instalar Dependencias

```bash
# Instalar uv (si no lo tienes)
pip install uv

# Instalar dependencias del proyecto
uv sync
```

## Paso 3: Configurar Token

1. Edita el archivo `.env` (ya existe en el proyecto)
2. Añade tu token de Discord:

```env
DISCORD_TOKEN=tu_token_aqui
```

### ¿No tienes un token?

1. Ve a https://discord.com/developers/applications
2. Crea una nueva aplicación
3. Ve a "Bot" → "Add Bot"
4. Copia el token
5. **Importante**: Activa estos intents en la sección Bot:
   - ✅ MESSAGE CONTENT INTENT
   - ✅ PRESENCE INTENT
   - ✅ SERVER MEMBERS INTENT

## Paso 4: Invitar el Bot

1. En el Developer Portal, ve a OAuth2 → URL Generator
2. Selecciona scopes:
   - ✅ `bot`
   - ✅ `applications.commands`
3. Selecciona permisos:
   - ✅ Read Messages/View Channels
   - ✅ Send Messages
   - ✅ Embed Links
   - ✅ Connect
   - ✅ Speak
4. Copia la URL generada y ábrela en tu navegador
5. Selecciona tu servidor y autoriza

## Paso 5: Ejecutar el Bot

```bash
uv run bot
```

O alternativamente:

```bash
python -m bot.main
```

Deberías ver:

```
INFO - Bot conectado como TuBot#1234 (ID: ...)
INFO - Conectado a 1 servidor(es)
```

## Paso 6: Probar el Bot

En Discord, en un canal de texto:

```
!play never gonna give you up
```

El bot debería:
1. Unirse a tu canal de voz
2. Buscar la canción en YouTube
3. Empezar a reproducirla

## Comandos Básicos

```bash
!play <canción>    # Reproducir una canción
!pause             # Pausar
!resume            # Reanudar
!skip              # Saltar canción
!queue             # Ver cola
!stop              # Detener y limpiar cola
!help              # Ver todos los comandos
```

## Solución Rápida de Problemas

### "DISCORD_TOKEN not found"
- Verifica que el archivo `.env` existe
- Verifica que el token está correctamente copiado (sin espacios)

### "Invalid Discord token"
- Regenera el token en el Developer Portal
- Asegúrate de copiar el token completo

### No se reproduce audio
- Verifica FFmpeg: `ffmpeg -version`
- Asegúrate de que FFmpeg está en el PATH
- Reinicia el bot

### El bot no responde
- Verifica que MESSAGE CONTENT INTENT está activado
- Verifica que el bot tiene permisos en el canal
- Revisa los logs en `bot.log`

## Siguiente Paso

Lee el [README.md](README.md) completo para más información sobre:
- Estructura del proyecto
- Desarrollo
- Características avanzadas
- Contribuir

## Ayuda

Si tienes problemas:
1. Revisa `bot.log` para ver errores detallados
2. Verifica que todos los requisitos están instalados
3. Abre un issue en GitHub con los logs

¡Disfruta de tu bot de música! 🎵
