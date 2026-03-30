# make.ps1 - Makefile equivalent for Windows PowerShell
# Discord Music Bot - Development Commands

param(
    [Parameter(Position=0)]
    [string]$Command = "help",
    
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$Args
)

function Show-Help {
    Write-Host "Discord Music Bot - Development Commands" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Setup:" -ForegroundColor Yellow
    Write-Host "  .\make.ps1 install       Install all dependencies"
    Write-Host "  .\make.ps1 install-dev   Install with dev dependencies"
    Write-Host ""
    Write-Host "Testing:" -ForegroundColor Yellow
    Write-Host "  .\make.ps1 test          Run all tests"
    Write-Host "  .\make.ps1 test-cov      Run tests with coverage report"
    Write-Host "  .\make.ps1 test-fast     Run tests without coverage"
    Write-Host "  .\make.ps1 test-file <file>  Run specific test file"
    Write-Host ""
    Write-Host "Code Quality:" -ForegroundColor Yellow
    Write-Host "  .\make.ps1 lint          Run ruff linter"
    Write-Host "  .\make.ps1 format        Format code with ruff"
    Write-Host "  .\make.ps1 type-check    Run mypy type checker"
    Write-Host "  .\make.ps1 check-all     Run all checks (lint + type + test)"
    Write-Host ""
    Write-Host "Running:" -ForegroundColor Yellow
    Write-Host "  .\make.ps1 run           Run the bot"
    Write-Host "  .\make.ps1 verify        Verify setup"
    Write-Host ""
    Write-Host "Cleanup:" -ForegroundColor Yellow
    Write-Host "  .\make.ps1 clean         Remove cache and build files"
    Write-Host ""
    Write-Host "Examples:" -ForegroundColor Green
    Write-Host "  .\make.ps1 test-file tests\test_utils.py"
    Write-Host "  .\make.ps1 test-cov"
}

function Install {
    Write-Host "Installing dependencies..." -ForegroundColor Cyan
    uv sync
}

function Install-Dev {
    Write-Host "Installing with dev dependencies..." -ForegroundColor Cyan
    uv sync --extra dev
}

function Run-Tests {
    Write-Host "Running tests..." -ForegroundColor Cyan
    uv run pytest -v
}

function Run-TestsCov {
    Write-Host "Running tests with coverage..." -ForegroundColor Cyan
    uv run pytest --cov=src --cov-report=html --cov-report=term-missing
    Write-Host ""
    Write-Host "Coverage report generated in htmlcov\index.html" -ForegroundColor Green
    Write-Host "Opening coverage report..." -ForegroundColor Cyan
    Start-Process "htmlcov\index.html"
}

function Run-TestsFast {
    Write-Host "Running tests (fast)..." -ForegroundColor Cyan
    uv run pytest -v --no-cov
}

function Run-TestFile {
    param([string]$File)
    
    if (-not $File) {
        Write-Host "Error: Please specify a test file" -ForegroundColor Red
        Write-Host "Usage: .\make.ps1 test-file tests\test_utils.py" -ForegroundColor Yellow
        exit 1
    }
    
    Write-Host "Running tests in $File..." -ForegroundColor Cyan
    uv run pytest -v $File
}

function Run-Lint {
    Write-Host "Running linter..." -ForegroundColor Cyan
    uv run ruff check .
}

function Run-Format {
    Write-Host "Formatting code..." -ForegroundColor Cyan
    uv run ruff format .
}

function Run-TypeCheck {
    Write-Host "Running type checker..." -ForegroundColor Cyan
    uv run mypy src/
}

function Run-CheckAll {
    Write-Host "Running all checks..." -ForegroundColor Cyan
    Run-Lint
    Run-TypeCheck
    Run-Tests
}

function Run-Bot {
    Write-Host "Starting Discord bot..." -ForegroundColor Cyan
    uv run bot
}

function Run-Verify {
    Write-Host "Verifying setup..." -ForegroundColor Cyan
    uv run python verify_setup.py
}

function Clean {
    Write-Host "Cleaning up..." -ForegroundColor Cyan
    
    # Remove directories
    $directories = @(
        ".pytest_cache",
        "htmlcov",
        ".mypy_cache",
        ".ruff_cache",
        "dist",
        "build"
    )
    
    foreach ($dir in $directories) {
        if (Test-Path $dir) {
            Write-Host "  Removing $dir..." -ForegroundColor Gray
            Remove-Item -Path $dir -Recurse -Force
        }
    }
    
    # Remove files
    if (Test-Path ".coverage") {
        Remove-Item -Path ".coverage" -Force
    }
    if (Test-Path "coverage.xml") {
        Remove-Item -Path "coverage.xml" -Force
    }
    
    # Remove __pycache__ directories
    Write-Host "  Removing __pycache__ directories..." -ForegroundColor Gray
    Get-ChildItem -Path . -Filter "__pycache__" -Recurse -Directory | Remove-Item -Recurse -Force
    
    # Remove .pyc files
    Write-Host "  Removing .pyc files..." -ForegroundColor Gray
    Get-ChildItem -Path . -Filter "*.pyc" -Recurse -File | Remove-Item -Force
    
    # Remove .pyo files
    Write-Host "  Removing .pyo files..." -ForegroundColor Gray
    Get-ChildItem -Path . -Filter "*.pyo" -Recurse -File | Remove-Item -Force
    
    # Remove .log files (optional - comment out if you want to keep logs)
    # Write-Host "  Removing .log files..." -ForegroundColor Gray
    # Get-ChildItem -Path . -Filter "*.log" -Recurse -File | Remove-Item -Force
    
    Write-Host "Cleanup complete!" -ForegroundColor Green
}

function Dev-Setup {
    Write-Host "Setting up development environment..." -ForegroundColor Cyan
    Install-Dev
    Write-Host ""
    Write-Host "Development environment ready!" -ForegroundColor Green
    Write-Host "Run '.\make.ps1 test' to verify setup" -ForegroundColor Yellow
}

function Pre-Commit {
    Write-Host "Running pre-commit checks..." -ForegroundColor Cyan
    Run-Format
    Run-Lint
    Run-TypeCheck
    Run-TestsFast
    Write-Host ""
    Write-Host "Pre-commit checks passed!" -ForegroundColor Green
}

# Main command router
switch ($Command.ToLower()) {
    "help" { Show-Help }
    "install" { Install }
    "install-dev" { Install-Dev }
    "test" { Run-Tests }
    "test-cov" { Run-TestsCov }
    "test-fast" { Run-TestsFast }
    "test-file" { Run-TestFile $Args[0] }
    "lint" { Run-Lint }
    "format" { Run-Format }
    "type-check" { Run-TypeCheck }
    "check-all" { Run-CheckAll }
    "run" { Run-Bot }
    "verify" { Run-Verify }
    "clean" { Clean }
    "dev-setup" { Dev-Setup }
    "pre-commit" { Pre-Commit }
    default {
        Write-Host "Unknown command: $Command" -ForegroundColor Red
        Write-Host ""
        Show-Help
        exit 1
    }
}
