#!/usr/bin/env python3
"""Verification script to check if the bot is properly set up."""

import sys
from pathlib import Path

# Fix encoding for Windows console
if sys.platform == "win32":
    import io

    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def check_file(filepath: str, description: str) -> bool:
    """Check if a file exists.

    Args:
        filepath: Path to file
        description: Description of the file

    Returns:
        True if file exists
    """
    path = Path(filepath)
    exists = path.exists()
    status = "[OK]" if exists else "[FAIL]"
    print(f"{status} {description}: {filepath}")
    return exists


def check_import(module: str, description: str) -> bool:
    """Check if a module can be imported.

    Args:
        module: Module name
        description: Description of the module

    Returns:
        True if import succeeds
    """
    try:
        __import__(module)
        print(f"[OK] {description}: {module}")
        return True
    except ImportError as e:
        print(f"[FAIL] {description}: {module} - {e}")
        return False


def main() -> None:
    """Run verification checks."""
    print("Verificando configuración del bot...\n")

    all_ok = True

    # Check core files
    print("Archivos principales:")
    all_ok &= check_file("src/bot/main.py", "Main entry point")
    all_ok &= check_file("src/bot/music_cog.py", "Music cog")
    all_ok &= check_file("src/bot/queue_manager.py", "Queue manager")
    all_ok &= check_file("src/bot/youtube_client.py", "YouTube client")
    all_ok &= check_file("src/bot/utils.py", "Utilities")
    print()

    # Check documentation
    print("Documentación:")
    all_ok &= check_file("README.md", "README")
    all_ok &= check_file("docs/QUICKSTART.md", "Quick start guide")
    all_ok &= check_file("docs/TESTING.md", "Testing guide")
    all_ok &= check_file("AGENTS.md", "Agent guidelines")
    print()

    # Check configuration
    print("Configuración:")
    all_ok &= check_file(".env.example", "Environment template")
    env_exists = check_file(".env", "Environment file")
    all_ok &= check_file("pyproject.toml", "Project config")
    print()

    # Check dependencies
    print("Dependencias:")
    deps_ok = True
    deps_ok &= check_import("discord", "discord.py")
    deps_ok &= check_import("dotenv", "python-dotenv")
    deps_ok &= check_import("yt_dlp", "yt-dlp")

    if not deps_ok:
        print("[WARN] Ejecuta 'uv sync' para instalar dependencias")
        print("       o ejecuta este script con: uv run python verify_setup.py")
    print()

    # Check FFmpeg
    print("FFmpeg:")
    import subprocess

    try:
        result = subprocess.run(
            ["ffmpeg", "-version"], capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            print("[OK] FFmpeg está instalado")
        else:
            print("[FAIL] FFmpeg no funciona correctamente")
            all_ok = False
    except FileNotFoundError:
        print("[FAIL] FFmpeg no está instalado o no está en el PATH")
        all_ok = False
    except Exception as e:
        print(f"[WARN] No se pudo verificar FFmpeg: {e}")
    print()

    # Check .env token
    if env_exists:
        print("Token de Discord:")
        import os

        from dotenv import load_dotenv

        load_dotenv()
        token = os.getenv("DISCORD_TOKEN")
        if token and len(token) > 20:
            print(f"[OK] Token configurado (longitud: {len(token)})")
        else:
            print("[FAIL] Token no configurado o inválido en .env")
            all_ok = False
        print()

    # Final result
    print("=" * 50)
    if all_ok:
        print("Todo listo. El bot está correctamente configurado.")
        print("\nPara ejecutar el bot:")
        print("  uv run bot")
        print("  o")
        print("  python -m bot.main")
    else:
        print("Hay problemas con la configuración.")
        print("\nRevisa los errores arriba y consulta docs/QUICKSTART.md")
        sys.exit(1)


if __name__ == "__main__":
    main()
