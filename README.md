# Discord Music Bot

Bot de música para Discord que reproduce audio de YouTube por URL o búsqueda, con cola por servidor y controles de reproducción.

## Características

- Reproducción desde YouTube por URL directa, búsqueda de texto o playlist
- Comandos con prefijo `!` y comandos slash `/`, con sugerencias al escribir la canción
- Panel de la canción en curso con progreso y botones para pausar, saltar, repetir y ver la cola
- Autoplay de canciones parecidas cuando se acaba la cola
- Letra de la canción en curso o de la que pidas (LRCLIB)
- Cola independiente por servidor
- Controles de reproducción: pausar, reanudar, saltar, detener, ir a un momento, bucle, mezcla, velocidad y volumen
- Consulta de la cola y de la canción en curso
- Mensajes de usuario en español y registro de actividad en consola y archivo

## Requisitos

- Python 3.11 o superior
- FFmpeg instalado en el PATH del sistema
- Un token de bot de Discord

### Instalar FFmpeg

Windows:
1. Descarga FFmpeg desde [ffmpeg.org](https://ffmpeg.org/download.html).
2. Extrae el archivo y añade la carpeta `bin` al PATH del sistema.
3. Comprueba la instalación con `ffmpeg -version`.

Linux (Ubuntu/Debian):
```bash
sudo apt update
sudo apt install ffmpeg
```

macOS:
```bash
brew install ffmpeg
```

## Instalación

1. Clona el repositorio:
```bash
git clone <repository-url>
cd discord-music-bot
```

2. Instala las dependencias con `uv`:
```bash
# Instalar uv si no lo tienes
pip install uv

# Instalar dependencias del proyecto
uv sync
```

3. Configura el token del bot:
```bash
# Copiar el archivo de ejemplo
cp .env.example .env

# Editar .env y añadir tu token
# DISCORD_TOKEN=tu_token_aqui
```

### Obtener un token de Discord

1. Abre el [Discord Developer Portal](https://discord.com/developers/applications) y crea una aplicación.
2. En la sección "Bot", pulsa "Add Bot", copia el token y guárdalo en `.env`.
3. Activa los Privileged Gateway Intents necesarios:
   - MESSAGE CONTENT INTENT
   - SERVER MEMBERS INTENT (opcional)
4. En OAuth2 > URL Generator, selecciona los scopes `bot` y `applications.commands`.
5. Marca estos permisos: Read Messages/View Channels, Send Messages, Embed Links, Connect y Speak.
6. Abre la URL generada para invitar al bot a tu servidor.

## Uso

### Ejecutar el bot en local

```bash
# Usando uv
uv run bot

# O directamente con Python
python -m bot.main

# Usando make (Linux/macOS)
make run

# Usando make.ps1 (Windows PowerShell)
.\make.ps1 run
```

### Ejecutar el bot en Azure (bajo demanda, $0/mes)

El proyecto se despliega en **Azure Container Apps** (región `germanywestcentral`, plan Consumption, `0.5 vCPU` / `1 GiB`) usando **GitHub Actions** y **GitHub Container Registry (`ghcr.io`)**, con coste **$0/mes** siempre que se mantenga por debajo del *Free Grant* mensual (~100 horas/mes de uso activo).

#### 1. Encender y apagar el bot
1. Abre tu repositorio en GitHub (web o app móvil) y ve a la pestaña **Actions**.
2. Selecciona el workflow **Bot Control (Start / Stop)** y pulsa **Run workflow**.
3. Elige:
   - **`start`**: escala el bot a `1` réplica (en ~15–30 segundos aparecerá conectado en Discord).
   - **`stop`**: escala el bot a `0` réplicas (`$0/h`).
4. Además, el workflow incluye un apagado automático diario a las **04:00 UTC** para evitar que el bot se quede encendido por descuido.

#### 2. Despliegue automático (CI/CD)
Cada `push` a la rama `main` ejecuta `.github/workflows/ci-cd.yml`:
1. Pasa `ruff check`, `ruff format --check`, `mypy` y `pytest`.
2. Construye y publica la imagen Docker en `ghcr.io/pabloviniegra/discord-music-bot`.
3. Actualiza el Container App `ca-discord-music-bot-prod-fc6c` autenticándose mediante OIDC (sin secretos permanentes de Azure).

#### 3. Usar el bot en tu servidor de Discord
1. Asegúrate de haber invitado el bot a tu servidor con **MESSAGE CONTENT INTENT** activado y permisos `View Channels`, `Send Messages`, `Embed Links`, `Connect` y `Speak` (ver [Obtener un token de Discord](#obtener-un-token-de-discord)).
2. Enciende el bot con **Bot Control → `start`** y espera ~20 segundos hasta verlo *En línea* en Discord.
3. **Únete primero a un canal de voz** en tu servidor.
4. En cualquier canal de texto donde el bot tenga permisos, escribe `!play <canción o URL de YouTube>` (o `!p ...`). El bot entrará automáticamente a tu canal de voz y empezará a reproducir.
5. Cuando termines, usa `!disconnect` (o sal del canal de voz para que se desconecte solo) y apágalo desde **Bot Control → `stop`**.

### Comandos

Todos los comandos menos `!help` funcionan también como comandos slash (`/play`, `/queue`...). El bot los publica al arrancar. Si no aparecen, vuelve a invitarlo con el scope `applications.commands`.

| Comando | Alias | Descripción |
|---------|-------|-------------|
| `!play <query/url>` | `!p` | Reproduce una canción o una playlist de YouTube |
| `!playnext <query/url>` | `!pn` | Pone la canción o playlist la primera de la cola |
| `!search <query>` | `!buscar` | Muestra cinco resultados para elegir uno |
| `!seek <momento>` | - | Va a un momento de la canción: `90`, `1:30` o `1:02:03` |
| `!pause` | - | Pausa la reproducción actual |
| `!resume` | - | Reanuda la reproducción |
| `!skip` | `!s` | Salta a la siguiente canción |
| `!skipto <pos>` | `!jump` | Salta a una canción de la cola. Descarta las anteriores, salvo con el bucle de cola |
| `!stop` | - | Detiene la reproducción y limpia la cola |
| `!queue` | `!q` | Muestra la cola actual |
| `!nowplaying` | `!np` | Muestra la canción actual |
| `!lyrics [canción]` | `!letra` | Muestra la letra de la canción actual o de la indicada |
| `!repeat` | - | Añade al final de la cola la última canción que ha sonado. Si el reproductor está inactivo y la cola está vacía, la reproduce enseguida |
| `!loop [canción/cola/off]` | - | Repite la canción o la cola entera. Sin argumento, activa el bucle de la canción o quita el que haya |
| `!autoplay` | `!ap` | Activa o desactiva las canciones parecidas al acabarse la cola |
| `!shuffle` | `!mix` | Mezcla la cola de forma aleatoria |
| `!clear` | `!clr` | Limpia todas las canciones de la cola |
| `!remove <pos>` | `!rm` | Elimina una canción de la cola por su posición |
| `!move <desde> <hasta>` | `!mv` | Cambia de posición una canción de la cola |
| `!speed <0.25-2.0>` | `!tempo` | Cambia la velocidad de reproducción |
| `!volume <0-200>` | `!vol` | Ajusta el volumen de reproducción |
| `!disconnect` | `!dc`, `!leave` | Desconecta el bot del canal de voz |
| `!help` | - | Muestra la ayuda de comandos |

Cada servidor recuerda su última canción, incluso si se vacía la cola o el bot sale del canal. El historial se borra al reiniciar el bot.

Las playlists se cargan desde su enlace (`https://www.youtube.com/playlist?list=...`) hasta llenar la cola. Un enlace a un vídeo dentro de una playlist (`watch?v=...&list=...`) reproduce solo ese vídeo.

### Ejemplos

```bash
# Reproducir por URL
!play https://www.youtube.com/watch?v=dQw4w9WgXcQ

# Buscar y reproducir
!play never gonna give you up

# Ver la cola
!queue

# Saltar canción
!skip
```

## Estructura del proyecto

```
discord-music-bot/
├── src/
│   └── bot/
│       ├── __init__.py
│       ├── audio_source.py   # Fuente de audio de FFmpeg
│       ├── embeds.py         # Embeds de canciones y cola
│       ├── http_client.py    # Peticiones a APIs JSON
│       ├── lyrics.py         # Letras de LRCLIB
│       ├── main.py           # Punto de entrada del bot
│       ├── messages.py       # Mensajes al usuario
│       ├── music_cog.py      # Comandos de música
│       ├── now_playing.py    # Panel de reproducción con botones
│       ├── queue_manager.py  # Gestión de colas
│       ├── search_view.py    # Menú de resultados de búsqueda
│       ├── youtube_client.py # Wrapper de yt-dlp
│       └── utils.py          # Funciones utilitarias
├── .env                      # Variables de entorno (no commiteado)
├── .env.example              # Ejemplo de variables de entorno
├── pyproject.toml            # Configuración del proyecto
├── AGENTS.md                 # Guía para agentes de IA
└── README.md                 # Este archivo
```

## Desarrollo

### Estilo de código

El código sigue PEP 8, usa type hints y docstrings en estilo Google, registra eventos con `logging` en lugar de `print()` y mantiene todos los mensajes al usuario en español (ver `AGENTS.md`).

### Comandos de desarrollo

En Linux y macOS (`Makefile`):
```bash
make help          # Ver todos los comandos disponibles
make install-dev   # Instalar dependencias de desarrollo
make test          # Ejecutar tests
make test-cov      # Ejecutar tests con cobertura
make lint          # Linter con ruff
make format        # Formatear código
make run           # Ejecutar el bot
make clean         # Limpiar archivos temporales
```

En Windows PowerShell (`make.ps1`):
```powershell
.\make.ps1 help          # Ver todos los comandos disponibles
.\make.ps1 install-dev   # Instalar dependencias de desarrollo
.\make.ps1 test          # Ejecutar tests
.\make.ps1 test-cov      # Ejecutar tests con cobertura
.\make.ps1 lint          # Linter con ruff
.\make.ps1 format        # Formatear código
.\make.ps1 run           # Ejecutar el bot
.\make.ps1 clean         # Limpiar archivos temporales
```

### Añadir dependencias

```bash
# Añadir una dependencia
uv add nombre-paquete

# Añadir una dependencia de desarrollo
uv add --dev nombre-paquete

# Eliminar una dependencia
uv remove nombre-paquete
```

### Logging

La salida de consola muestra mensajes de nivel INFO o superior, y `bot.log` guarda el registro completo.

## Solución de problemas

### El bot no se conecta

- Comprueba que el token en `.env` sea correcto.
- Verifica que los intents estén activados en el Developer Portal.
- Revisa `bot.log`.

### No se reproduce audio

- Comprueba que FFmpeg esté instalado y en el PATH con `ffmpeg -version`.
- Revisa los permisos del bot en el canal de voz.

### Error al extraer video

- Los videos bloqueados por región, privados o eliminados fallarán al extraerse.
- Actualiza `yt-dlp` cuando YouTube cambie su API: `uv sync --upgrade-package yt-dlp`.
- Revisa `bot.log`; los errores de `yt-dlp` llevan el prefijo `yt-dlp:`.

### El bot se desconecta solo

Si el bot queda solo en un canal de voz, limpia la cola y se desconecta automáticamente.

## Características pendientes

- [x] Soporte para playlists
- [x] Modo loop/repetición (`!loop`)
- [x] Control de volumen (`!volume`)
- [x] Control de velocidad (`!speed`)
- [ ] Otros filtros de audio
- [x] Comandos slash (/)
- [ ] Panel web de control
- [ ] Soporte para otras plataformas (Spotify, SoundCloud)

## Licencia

Licencia MIT.

## Contribuir

1. Haz fork del repositorio.
2. Crea una rama para el cambio (`git checkout -b feature/nombre`).
3. Sigue las pautas de `AGENTS.md` y ejecuta los tests antes de hacer commit.
4. Sube la rama y abre un Pull Request.

## Soporte

Si encuentras un problema, revisa [Solución de problemas](#solución-de-problemas), busca en los [Issues](../../issues) existentes o abre uno nuevo con los logs relevantes.

## Créditos

- [discord.py](https://github.com/Rapptz/discord.py) (librería de Discord)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) (extracción de audio de YouTube)
- [FFmpeg](https://ffmpeg.org/) (procesamiento de audio)
