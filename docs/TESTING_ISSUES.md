# Análisis de problemas con tests unitarios

## Resumen

El proyecto tenía 41 tests pasando y 1 error causado por configurar `logging` a nivel de módulo, lo que dejaba `bot.log` abierto y disparaba un `ResourceWarning` en pytest (41/42 exitosos, 97.6%).

## Problema principal: logging a nivel de módulo

### Error observado

```
ERROR tests/test_queue_manager.py::TestGuildQueue::test_next_song_from_queue
pytest.PytestUnraisableExceptionWarning: Exception ignored in: 
<_io.FileIO name='bot.log' mode='ab' closefd=True>
ResourceWarning: unclosed file <_io.TextIOWrapper name='bot.log' mode='a' encoding='utf-8'>
```

### Causa raíz

En `src/bot/main.py`, el logging se configuraba al importar el módulo:

```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("discord_bot")
```

Cada vez que un test importaba `bot.main`, el `FileHandler` abría `bot.log` sin cerrarlo después. Pytest detectaba el recurso abierto como `ResourceWarning` y fallaba el primer test que provocaba el import (`test_queue_manager.py` -> `bot.queue_manager` -> `bot.main`). Los siguientes tests reutilizaban el módulo ya cacheado y no repetían el error.

## Opciones evaluadas

### Opción 1: mover la configuración de logging a una función (recomendada)

Permite separar la configuración de producción de la de tests y controlar cuándo se abren archivos.

```python
# src/bot/main.py
logger = logging.getLogger("discord_bot")


def setup_logging(log_file: str | None = "bot.log") -> None:
    """Configure logging for the bot."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
        force=True,
    )
```

En `tests/conftest.py`, una fixture de sesión con `autouse=True` configura logging solo por consola a nivel `WARNING`.

### Opción 2: cerrar el FileHandler con `atexit`

Garantiza el cierre al terminar el proceso, pero mantiene efectos secundarios al importar el módulo.

### Opción 3: silenciar el warning en pytest (descartada)

Añadir `ignore::pytest.PytestUnraisableExceptionWarning` oculta el síntoma sin cerrar el archivo y puede tapar otros fallos.

### Opción 4: configuración diferida (lazy logging)

Evita configurar en el import, aunque sigue dependiendo de estado global mutable (`_logging_configured`).

## Estado de la suite en el momento del análisis

Pasaban 41 tests: 15 en `test_queue_manager.py`, 13 en `test_utils.py` y 13 en `test_youtube_client.py`. Fallaba 1 test (`test_next_song_from_queue`) por el `ResourceWarning`.

## Plan aplicado

1. Crear `setup_logging()` en `src/bot/main.py` y llamarla al inicio de `main()`.
2. Añadir la fixture `setup_test_logging` en `tests/conftest.py` sin `FileHandler`.
3. Añadir tests unitarios para `setup_logging()`, `create_bot()`, `load_extensions()` y `MusicCog`.
4. Consolidar la configuración de pytest en `pyproject.toml` y eliminar `pytest.ini`.

## Comandos útiles

```bash
uv run pytest -v
uv run pytest --cov=src --cov-report=html
uv run pytest --tb=short -x
uv run pytest -W default
```

## Referencias

- [Pytest resource warnings](https://docs.pytest.org/en/stable/how-to/capture-warnings.html#resource-warnings)
- [Python logging howto](https://docs.python.org/3/howto/logging.html#logging-basic-tutorial)
- [Python logging cookbook](https://docs.python.org/3/howto/logging-cookbook.html)
- [discord.py logging](https://discordpy.readthedocs.io/en/stable/logging.html)
