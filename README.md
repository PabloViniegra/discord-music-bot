# Discord Music Bot

Un bot de música para Discord que reproduce videos de YouTube con soporte para colas, controles de reproducción y búsqueda.

## Características

- 🎵 Reproducción de música desde YouTube (URL directa o búsqueda)
- 📝 Sistema de colas por servidor
- ⏯️ Controles de reproducción completos (pausar, reanudar, saltar, detener)
- 🔍 Búsqueda automática de videos
- 📊 Visualización de cola y canción actual
- 🌐 Mensajes en español
- 🔒 Manejo robusto de errores
- 📝 Logging completo

## Requisitos

- Python 3.11+
- FFmpeg (instalado en el sistema)
- Token de bot de Discord

### Instalar FFmpeg

**Windows:**
1. Descarga FFmpeg desde [ffmpeg.org](https://ffmpeg.org/download.html)
2. Extrae el archivo y añade la carpeta `bin` al PATH del sistema
3. Verifica con: `ffmpeg -version`

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

## Instalación

1. **Clonar el repositorio:**
```bash
git clone <repository-url>
cd discord-music-bot
```

2. **Instalar dependencias con uv:**
```bash
# Instalar uv si no lo tienes
pip install uv

# Instalar dependencias del proyecto
uv sync
```

3. **Configurar el token del bot:**
```bash
# Copiar el archivo de ejemplo
cp .env.example .env

# Editar .env y añadir tu token
# DISCORD_TOKEN=tu_token_aqui
```

### Obtener un Token de Discord

1. Ve a [Discord Developer Portal](https://discord.com/developers/applications)
2. Crea una nueva aplicación
3. Ve a la sección "Bot"
4. Haz clic en "Add Bot"
5. Copia el token y guárdalo en `.env`
6. Activa los siguientes **Privileged Gateway Intents**:
   - MESSAGE CONTENT INTENT
   - SERVER MEMBERS INTENT (opcional)
7. Ve a OAuth2 > URL Generator
8. Selecciona los scopes: `bot`, `applications.commands`
9. Selecciona los permisos del bot:
   - Read Messages/View Channels
   - Send Messages
   - Embed Links
   - Connect
   - Speak
10. Usa la URL generada para invitar el bot a tu servidor

## Uso

### Ejecutar el bot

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

### Comandos

| Comando | Alias | Descripción |
|---------|-------|-------------|
| `!play <query/url>` | `!p` | Reproduce una canción de YouTube |
| `!pause` | - | Pausa la reproducción actual |
| `!resume` | - | Reanuda la reproducción |
| `!skip` | `!s` | Salta a la siguiente canción |
| `!stop` | - | Detiene la reproducción y limpia la cola |
| `!queue` | `!q` | Muestra la cola actual |
| `!nowplaying` | `!np` | Muestra la canción actual |
| `!disconnect` | `!dc`, `!leave` | Desconecta el bot del canal de voz |
| `!help` | - | Muestra la ayuda de comandos |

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

## Estructura del Proyecto

```
discord-music-bot/
├── src/
│   └── bot/
│       ├── __init__.py
│       ├── main.py           # Punto de entrada del bot
│       ├── music_cog.py      # Comandos de música
│       ├── queue_manager.py  # Gestión de colas
│       ├── youtube_client.py # Wrapper de yt-dlp
│       └── utils.py          # Funciones utilitarias
├── .env                      # Variables de entorno (no commiteado)
├── .env.example              # Ejemplo de variables de entorno
├── pyproject.toml            # Configuración del proyecto
├── AGENTS.md                 # Guía para agentes de IA
└── README.md                 # Este archivo
```

## Desarrollo

### Estilo de Código

El proyecto sigue las guías de estilo definidas en `AGENTS.md`:

- **PEP 8** para estilo de código
- **Type hints** obligatorios
- **Google-style docstrings**
- **Logging** en lugar de print()
- **Mensajes en español** para usuarios

### Comandos de Desarrollo

El proyecto incluye scripts `make` para simplificar tareas comunes:

**Linux/macOS (Makefile):**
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

**Windows (PowerShell):**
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

### Añadir Dependencias

```bash
# Añadir una dependencia
uv add nombre-paquete

# Añadir una dependencia de desarrollo
uv add --dev nombre-paquete

# Eliminar una dependencia
uv remove nombre-paquete
```

### Logging

Los logs se guardan en:
- **Consola**: Nivel INFO y superior
- **Archivo `bot.log`**: Todos los niveles

## Solución de Problemas

### El bot no se conecta

- Verifica que el token en `.env` sea correcto
- Asegúrate de que los intents estén activados en el Developer Portal
- Revisa los logs en `bot.log`

### No se reproduce audio

- Verifica que FFmpeg esté instalado: `ffmpeg -version`
- Asegúrate de que FFmpeg esté en el PATH del sistema
- Revisa los permisos del bot en el servidor de Discord

### Error al extraer video

- Algunos videos pueden estar bloqueados por región
- Videos privados o eliminados no funcionarán
- Actualiza yt-dlp: `uv add yt-dlp --upgrade`

### El bot se desconecta solo

- Esto es normal si el bot queda solo en el canal de voz
- El bot se desconecta automáticamente para ahorrar recursos

## Características Futuras

- [ ] Soporte para playlists
- [ ] Modo loop/repetición
- [ ] Control de volumen
- [ ] Filtros de audio
- [ ] Comandos slash (/)
- [ ] Panel web de control
- [ ] Soporte para otras plataformas (Spotify, SoundCloud)

## Licencia

Este proyecto está bajo la licencia MIT.

## Contribuir

Las contribuciones son bienvenidas. Por favor:

1. Fork el proyecto
2. Crea una rama para tu feature (`git checkout -b feature/AmazingFeature`)
3. Commit tus cambios siguiendo las guías de `AGENTS.md`
4. Push a la rama (`git push origin feature/AmazingFeature`)
5. Abre un Pull Request

## Soporte

Si encuentras algún problema o tienes preguntas:

1. Revisa la sección de [Solución de Problemas](#solución-de-problemas)
2. Busca en los [Issues](../../issues) existentes
3. Crea un nuevo Issue si es necesario

## Créditos

- [discord.py](https://github.com/Rapptz/discord.py) - Librería de Discord
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) - Descargador de YouTube
- [FFmpeg](https://ffmpeg.org/) - Procesamiento de audio
