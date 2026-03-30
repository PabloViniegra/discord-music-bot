# Learning: incidente de reproduccion en Discord Music Bot (2026-03-30)

## Resumen

Se detectaron dos fallos consecutivos en `!play`:

1. El bot no podia conectar al canal de voz (`WebSocket closed with 4017`).
2. Despues de conectar, la cancion no sonaba o terminaba casi al instante.

Ambos problemas quedaron resueltos.

## Que fallaba

### 1) Falla de conexion a voz (codigo 4017)

- Sintoma: reintentos de handshake de voz y cierre con `4017`.
- Efecto: el bot no llegaba a entrar al canal de voz.

### 2) Falla de reproduccion (403 / fin inmediato)

- Sintoma: `yt-dlp` devolvia URLs que FFmpeg no podia consumir de forma estable (`HTTP 403`) o que terminaban enseguida.
- Efecto: el bot mostraba `Started playback`, pero no se escuchaba audio y `!pause` decia que no habia nada sonando.

## Causas raiz

### 1) DAVE/E2EE obligatorio en Discord

Desde marzo 2026 Discord exige E2EE/DAVE en voz. La version/instalacion previa de `discord.py` no estaba preparada para eso.

### 2) Flujo de audio fragil

- La logica mezclaba extraccion/streaming con un camino de descarga (`download=True`) que generaba 403.
- Se dependia de un `audio_url` no siempre apto para FFmpeg.
- `yt-dlp` estaba en una version antigua para el estado actual de YouTube.

## Como se soluciono

## 1) Conexion de voz

- Se actualizo a `discord-py[voice]>=2.7.1`.
- Se instalo soporte DAVE (`davey`) via extra `voice`.
- Se agrego manejo explicito de `4017` con mensaje claro al usuario.
- Se desactivo `reconnect` en el `connect()` inicial para evitar reintentos ruidosos cuando la causa es no recuperable.

## 2) Reproduccion

- Se simplifico el flujo de `!play`:
  - extraer info con `YouTubeClient`
  - pedir URL fresca al reproducir
  - crear `FFmpegPCMAudio` directo con esa URL
- Se elimino la dependencia de la ruta de descarga para reproducir en vivo.
- Se agrego seleccion explicita de formatos de audio directos y estables (audio-only).
- Se actualizo dependencia a `yt-dlp>=2026.3.17`.

## Cambios clave aplicados

- `src/bot/music_cog.py`: conexion de voz mas robusta y construccion de fuente de audio simplificada.
- `src/bot/youtube_client.py`: seleccion de formato de audio directo (`_select_audio_format`) y uso consistente de URL fresca.
- `pyproject.toml`: actualizacion de dependencias (`discord-py[voice]`, `yt-dlp`).
- `tests/test_music_cog.py` y `tests/test_youtube_client.py`: cobertura para errores de voz y seleccion de formato.

## Como evitar este error a futuro

1. Mantener dependencias de voz y YouTube actualizadas (`discord-py[voice]`, `yt-dlp`).
2. Evitar flujos mixtos download+stream para reproduccion en tiempo real.
3. Al reproducir, usar URL fresca y formato audio-only con URL directa.
4. Agregar smoke test periodico de FFmpeg (leer varios chunks antes de marcar reproduccion OK).
5. Registrar y monitorear:
   - codigos de cierre de voz (`4017`, etc.)
   - errores de FFmpeg/HTTP (`403`)
   - canciones que terminan en menos de 2-3 segundos.
6. Antes de actualizar entorno en Windows, cerrar el bot para evitar locks de `.venv` (por ejemplo `bot.exe`).

## Checklist rapido de diagnostico para proximas incidencias

1. Verificar handshake de voz y codigo de cierre.
2. Verificar version activa de `discord.py`, `davey` y `yt-dlp`.
3. Confirmar que `get_fresh_stream_url` retorna URL no vacia.
4. Probar lectura de chunks FFmpeg con esa URL.
5. Si falla, revisar seleccion de formato y headers HTTP.
