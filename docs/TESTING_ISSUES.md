# Análisis de Problemas con Tests Unitarios

## 📋 Resumen Ejecutivo

El proyecto tiene **41 tests pasando** y **1 error** causado por un problema de configuración de logging a nivel de módulo que crea archivos no cerrados (ResourceWarning).

**Estado actual:** 97.6% tests exitosos (41/42)

---

## 🔴 Problema Principal: Logging a Nivel de Módulo

### Descripción del Error

```
ERROR tests/test_queue_manager.py::TestGuildQueue::test_next_song_from_queue
pytest.PytestUnraisableExceptionWarning: Exception ignored in: 
<_io.FileIO name='bot.log' mode='ab' closefd=True>
ResourceWarning: unclosed file <_io.TextIOWrapper name='bot.log' mode='a' encoding='utf-8'>
```

### Causa Raíz

En `src/bot/main.py` líneas 14-21, el logging se configura **a nivel de módulo** (fuera de cualquier función):

```python
# Configure logging  ← PROBLEMA: Se ejecuta al importar el módulo
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", encoding="utf-8"),  # ← Archivo nunca se cierra
    ],
)
logger = logging.getLogger("discord_bot")
```

**¿Por qué es un problema?**

1. **Se ejecuta al importar**: Cuando cualquier test importa algo de `bot.main`, este código se ejecuta inmediatamente
2. **Archivo abierto sin contexto**: El `FileHandler` abre `bot.log` pero nunca lo cierra porque está a nivel de módulo
3. **Pytest lo detecta**: Pytest detecta recursos no cerrados y genera un `ResourceWarning`
4. **Falla el test**: Con la configuración actual de pytest, esto causa que falle el test

### ¿Por qué solo afecta a 1 test?

El primer test que importa `bot.main` dispara el error. Los siguientes tests reutilizan el módulo ya importado, por lo que no vuelven a ejecutar el código de logging.

El test `test_next_song_from_queue` importa indirectamente `bot.main` a través de:
```
test_queue_manager.py → bot.queue_manager → bot.main (para logger)
```

---

## 🔧 Soluciones Propuestas

### Opción 1: Mover la Configuración de Logging a una Función (RECOMENDADO)

**Ventajas:**
- Solución limpia y profesional
- Mejor control del ciclo de vida
- Permite diferentes configuraciones para tests vs producción
- Fácil de mantener

**Implementación:**

```python
# src/bot/main.py

from __future__ import annotations

import logging
import os
import sys
from typing import Optional

import discord
from discord.ext import commands
from dotenv import load_dotenv

# Logger sin configuración a nivel de módulo
logger = logging.getLogger("discord_bot")


def setup_logging(log_file: Optional[str] = "bot.log") -> None:
    """Configure logging for the bot.
    
    Args:
        log_file: Path to log file, or None to disable file logging
    """
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
        force=True,  # Override any existing config
    )


def create_bot() -> commands.Bot:
    # ... resto del código ...


def main() -> None:
    """Main function to run the bot."""
    # Setup logging FIRST
    setup_logging()
    
    # Load environment variables
    load_dotenv()
    
    # ... resto del código ...
```

**Cambio en tests:**

```python
# tests/conftest.py

import pytest
import logging

@pytest.fixture(scope="session", autouse=True)
def setup_test_logging():
    """Configure logging for tests without file handlers."""
    from bot.main import setup_logging
    
    # Setup logging without file output for tests
    logging.basicConfig(
        level=logging.WARNING,  # Less verbose in tests
        format="%(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler()],
        force=True,
    )
```

---

### Opción 2: Usar Context Manager para FileHandler

**Ventajas:**
- Garantiza cierre del archivo
- Buena práctica de gestión de recursos

**Desventajas:**
- Más complejo
- El logging a nivel de módulo sigue siendo problemático

**Implementación:**

```python
import atexit

# Configure logging with proper cleanup
file_handler = logging.FileHandler("bot.log", encoding="utf-8")
stream_handler = logging.StreamHandler(sys.stdout)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[stream_handler, file_handler],
)

logger = logging.getLogger("discord_bot")

# Register cleanup
def cleanup_logging():
    file_handler.close()

atexit.register(cleanup_logging)
```

---

### Opción 3: Suprimir el Warning en Pytest (NO RECOMENDADO)

**Solo para debugging temporal:**

```toml
# pyproject.toml
[tool.pytest.ini_options]
filterwarnings = [
    "ignore::pytest.PytestUnraisableExceptionWarning",
]
```

**⚠️ Por qué NO es recomendado:**
- Oculta el problema real
- Puede ocultar otros problemas futuros
- No es una solución, solo oculta el síntoma

---

### Opción 4: Lazy Logging (Configuración Tardía)

**Ventajas:**
- No afecta los tests
- Simple de implementar

**Implementación:**

```python
# src/bot/main.py

logger = logging.getLogger("discord_bot")
_logging_configured = False


def _ensure_logging_configured() -> None:
    """Ensure logging is configured (idempotent)."""
    global _logging_configured
    if _logging_configured:
        return
    
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("bot.log", encoding="utf-8"),
        ],
    )
    _logging_configured = True


def create_bot() -> commands.Bot:
    _ensure_logging_configured()  # Configure here
    # ... resto del código ...


def main() -> None:
    _ensure_logging_configured()  # Configure here
    # ... resto del código ...
```

---

## 📊 Estado Actual de los Tests

### Tests que PASAN (41 tests)

#### ✅ Queue Manager (15 tests)
- `test_next_song_empty_queue`
- `test_next_song_fifo_order`
- `test_clear_queue`
- `test_get_upcoming_songs`
- `test_get_upcoming_songs_less_than_limit`
- `test_toggle_loop_mode`
- `test_loop_mode_repeats_current_song`
- `test_loop_mode_no_current_song`
- `test_queue_manager_initialization`
- `test_get_queue_creates_new_queue`
- `test_get_queue_returns_existing_queue`
- `test_get_queue_different_guilds`
- `test_remove_queue`
- `test_remove_nonexistent_queue`
- `test_multiple_guilds_independent_queues`

#### ✅ Utils (13 tests)
- `test_format_duration_zero_seconds`
- `test_format_duration_negative_seconds`
- `test_format_duration_seconds_only`
- `test_format_duration_minutes_and_seconds`
- `test_format_duration_hours_minutes_seconds`
- `test_format_duration_edge_cases`
- `test_truncate_string_no_truncation_needed`
- `test_truncate_string_exact_length`
- `test_truncate_string_needs_truncation`
- `test_truncate_string_default_max_length`
- `test_truncate_string_very_short_max_length`
- `test_truncate_string_empty_string`
- `test_truncate_string_unicode_characters`
- `test_truncate_string_max_length_three`

#### ✅ YouTube Client (13 tests)
- `test_youtube_client_initialization`
- `test_get_ffmpeg_options`
- `test_extract_info_with_url`
- `test_extract_info_with_search_query`
- `test_extract_info_no_data`
- `test_extract_info_empty_search_results`
- `test_extract_info_missing_fields`
- `test_extract_info_exception_handling`
- `test_extract_info_download_error`
- `test_extract_info_calls_ydl_correctly`
- `test_ydl_options_configuration`
- `test_ffmpeg_options_configuration`

### Tests con ERROR (1 test)

#### ❌ Queue Manager
- `test_next_song_from_queue` - ResourceWarning por logging

---

## 🎯 Recomendación Final

**Implementar Opción 1: Mover la Configuración de Logging a una Función**

### Plan de Acción

1. **Refactorizar `src/bot/main.py`:**
   - Crear función `setup_logging()`
   - Llamarla en `main()` antes de cualquier operación
   - Mantener el logger a nivel de módulo pero sin configuración

2. **Actualizar `tests/conftest.py`:**
   - Agregar fixture `setup_test_logging` con `autouse=True`
   - Configurar logging solo para consola en tests
   - Nivel `WARNING` o `ERROR` para reducir ruido

3. **Verificar:**
   ```bash
   uv run pytest -v
   # Debe pasar: 42/42 tests
   ```

4. **Bonus - Agregar tests para logging:**
   ```python
   # tests/test_main.py
   def test_setup_logging_creates_handlers():
       from bot.main import setup_logging
       setup_logging(log_file=None)  # No file in tests
       # Assert handlers are configured
   ```

---

## 📝 Notas Adicionales

### Otros Problemas Observados (Menores)

1. **Tests vacíos en `test_main.py`:**
   - Solo tiene una clase vacía: `TestBotErrorHandling`
   - Agregar tests para `create_bot()`, `load_extensions()`, handlers

2. **Tests vacíos en `test_music_cog.py`:**
   - Comentario: "Basic MusicCog tests removed due to logging initialization conflicts"
   - Después de arreglar el logging, reactivar estos tests

3. **Advertencia de pytest.ini:**
   ```
   WARNING: ignoring pytest config in pyproject.toml!
   ```
   - Existe un archivo `pytest.ini` que sobrescribe la configuración de `pyproject.toml`
   - Decisión: elegir uno solo (recomendado: usar solo `pyproject.toml`)

### Comandos Útiles para Testing

```bash
# Ejecutar todos los tests
uv run pytest -v

# Ejecutar un test específico
uv run pytest tests/test_queue_manager.py::TestGuildQueue::test_next_song_from_queue -v

# Ejecutar con coverage
uv run pytest --cov=src --cov-report=html

# Ver solo los tests que fallan
uv run pytest --tb=short -x

# Ver warnings detallados
uv run pytest -W default

# Ejecutar tests en paralelo (requiere pytest-xdist)
uv run pytest -n auto
```

---

## ✅ Checklist de Solución

- [ ] Crear función `setup_logging()` en `src/bot/main.py`
- [ ] Mover código de logging a la función
- [ ] Llamar `setup_logging()` en `main()`
- [ ] Agregar fixture de logging en `tests/conftest.py`
- [ ] Ejecutar tests: `uv run pytest -v`
- [ ] Verificar 42/42 tests pasan
- [ ] Reactivar tests comentados en `test_music_cog.py`
- [ ] Agregar tests para funciones en `test_main.py`
- [ ] Decidir entre `pytest.ini` vs `pyproject.toml`
- [ ] Actualizar `AGENTS.md` con la solución

---

## 🔗 Referencias

- [Pytest Resource Warnings](https://docs.pytest.org/en/stable/how-to/capture-warnings.html#resource-warnings)
- [Python Logging Best Practices](https://docs.python.org/3/howto/logging.html#logging-basic-tutorial)
- [Python Logging Cookbook](https://docs.python.org/3/howto/logging-cookbook.html)
- [Discord.py Logging](https://discordpy.readthedocs.io/en/stable/logging.html)
