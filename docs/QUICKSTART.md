# Guía rápida

Cómo arrancar el bot de música de Discord en unos minutos.

## Requisitos previos

1. Python 3.11 o superior
2. FFmpeg instalado y en el PATH
3. Un token de bot de Discord

## Paso 1: verificar FFmpeg

```bash
ffmpeg -version
```

Si no está instalado:
- Windows: descárgalo desde [ffmpeg.org](https://ffmpeg.org/download.html) y añade `bin` al PATH.
- Linux: `sudo apt install ffmpeg`
- macOS: `brew install ffmpeg`

## Paso 2: instalar dependencias

```bash
# Instalar uv (si no lo tienes)
pip install uv

# Instalar dependencias del proyecto
uv sync
```

## Paso 3: configurar el token

Edita `.env` (o créalo desde `.env.example`) y añade tu token de Discord:

```env
DISCORD_TOKEN=tu_token_aqui
```

### Cómo conseguir un token

1. Abre https://discord.com/developers/applications y crea una aplicación.
2. Ve a la pestaña "Bot", pulsa "Add Bot" y copia el token.
3. Activa estos intents en la sección Bot:
   - MESSAGE CONTENT INTENT
   - PRESENCE INTENT
   - SERVER MEMBERS INTENT

## Paso 4: invitar al bot

1. En el Developer Portal, entra en OAuth2 > URL Generator.
2. Selecciona los scopes `bot` y `applications.commands`.
3. Marca los permisos Read Messages/View Channels, Send Messages, Embed Links, Connect y Speak.
4. Abre la URL generada en el navegador, elige tu servidor y autoriza al bot.

## Paso 5: ejecutar el bot

```bash
uv run bot
```

También puedes iniciarlo con:

```bash
python -m bot.main
```

En consola aparecerá algo similar a:

```
INFO - Bot conectado como TuBot#1234 (ID: ...)
INFO - Conectado a 1 servidor(es)
```

## Paso 6: probar el bot

Entra en un canal de voz y escribe en un canal de texto:

```
!play never gonna give you up
```

El bot se unirá a tu canal de voz, buscará el video en YouTube y empezará la reproducción.

## Comandos básicos

```bash
!play <canción>    # Reproducir una canción
!pause             # Pausar
!resume            # Reanudar
!skip              # Saltar canción
!queue             # Ver cola
!stop              # Detener y limpiar cola
!help              # Ver todos los comandos
```

## Problemas frecuentes

### "DISCORD_TOKEN not found"
Comprueba que existe `.env` y que el token no tiene espacios extra.

### "Invalid Discord token"
Regenera el token en el Developer Portal y vuelve a copiarlo completo.

### No se reproduce audio
Verifica que `ffmpeg -version` responde en el PATH y reinicia el bot.

### El bot no responde
Revisa que MESSAGE CONTENT INTENT esté activado, que el bot tenga permisos en el canal y consulta `bot.log`.

## Más información

Consulta [README.md](../README.md) para ver la lista completa de comandos, la estructura del código y las instrucciones de desarrollo. Si algo falla, revisa `bot.log` o abre un issue en GitHub con el registro del error.
