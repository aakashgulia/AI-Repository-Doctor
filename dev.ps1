<#
.SYNOPSIS
    Development and DevOps task runner for AI Repository Doctor on Windows.

.EXAMPLE
    .\dev.ps1 install
    .\dev.ps1 test
    .\dev.ps1 backend
    .\dev.ps1 frontend
    .\dev.ps1 docker-up
#>

param (
    [Parameter(Position = 0)]
    [ValidateSet("help", "install", "test", "test-cov", "lint", "backend", "frontend", "dev", "clean", "docker-build", "docker-up", "docker-down", "doctor")]
    [string]$Task = "help"
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Locate Python in .venv or system
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
} else {
    $PythonExe = "python"
}

switch ($Task) {
    "help" {
        Write-Host "AI Repository Doctor - Development Automation Tasks" -ForegroundColor Cyan
        Write-Host "----------------------------------------------------"
        Write-Host "  .\dev.ps1 install       - Install Python and Node dependencies"
        Write-Host "  .\dev.ps1 test          - Run Pytest test suite"
        Write-Host "  .\dev.ps1 test-cov      - Run tests with code coverage"
        Write-Host "  .\dev.ps1 lint          - Validate syntax and code standards"
        Write-Host "  .\dev.ps1 backend       - Launch FastAPI backend server (port 8000)"
        Write-Host "  .\dev.ps1 frontend      - Launch React Vite dev server (port 5173)"
        Write-Host "  .\dev.ps1 doctor        - Run the Automated Doctor on latest commit"
        Write-Host "  .\dev.ps1 clean         - Clean cache directories and temp files"
        Write-Host "  .\dev.ps1 docker-build  - Build production Docker images"
        Write-Host "  .\dev.ps1 docker-up     - Start all containers via Docker Compose"
        Write-Host "  .\dev.ps1 docker-down   - Stop running containers"
    }

    "install" {
        Write-Host "==> Installing Python dependencies..." -ForegroundColor Green
        & $PythonExe -m pip install --upgrade pip
        & $PythonExe -m pip install -r (Join-Path $RootDir "requirements.txt")

        Write-Host "==> Installing Frontend dependencies..." -ForegroundColor Green
        Push-Location (Join-Path $RootDir "frontend")
        try { npm install } finally { Pop-Location }
    }

    "test" {
        Write-Host "==> Running Pytest test suite..." -ForegroundColor Green
        $env:PYTHONPATH = $RootDir
        & $PythonExe -m pytest (Join-Path $RootDir "tests") -v
    }

    "test-cov" {
        Write-Host "==> Running Pytest with coverage..." -ForegroundColor Green
        $env:PYTHONPATH = $RootDir
        & $PythonExe -m pytest (Join-Path $RootDir "tests") -v --cov=app --cov-report=term-missing
    }

    "lint" {
        Write-Host "==> Validating Python compilation..." -ForegroundColor Green
        & $PythonExe -m compileall -q (Join-Path $RootDir "app") (Join-Path $RootDir "tests")

        Write-Host "==> Running Frontend linter and typecheck..." -ForegroundColor Green
        Push-Location (Join-Path $RootDir "frontend")
        try {
            npm run lint
            npx tsc -b
        } finally {
            Pop-Location
        }
    }

    "backend" {
        Write-Host "==> Starting FastAPI backend on http://127.0.0.1:8000..." -ForegroundColor Green
        $env:PYTHONPATH = $RootDir
        $env:GIT_CONFIG_PARAMETERS = "'safe.directory=*'"
        Push-Location $RootDir
        try {
            & $PythonExe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload
        } finally {
            Pop-Location
        }
    }

    "frontend" {
        Write-Host "==> Starting React frontend on http://127.0.0.1:5173..." -ForegroundColor Green
        Push-Location (Join-Path $RootDir "frontend")
        try {
            npm run dev
        } finally {
            Pop-Location
        }
    }

    "doctor" {
        Write-Host "==> Running Automated Doctor on current repository..." -ForegroundColor Green
        $env:PYTHONPATH = $RootDir
        $env:GIT_CONFIG_PARAMETERS = "'safe.directory=*'"
        & $PythonExe -c @"
from app.reports.automated_doctor import AutomatedDoctor
import git

repo = git.Repo('$($RootDir.Replace('\', '/'))')
commits = list(repo.iter_commits(max_count=2))
to_c = commits[0].hexsha
from_c = commits[1].hexsha if len(commits) > 1 else commits[0].hexsha

doctor = AutomatedDoctor(repository_path='$($RootDir.Replace('\', '/'))')
report = doctor.analyze(from_commit=from_c, to_commit=to_c)
doctor.write_json(report)
doctor.write_markdown(report)
print('Report generated successfully in reports/automated-doctor/')
print('Regression detected:', report['summary']['regression_detected'])
"@
    }

    "clean" {
        Write-Host "==> Cleaning cache directories..." -ForegroundColor Green
        Get-ChildItem -Path $RootDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
        Get-ChildItem -Path $RootDir -Recurse -Directory -Filter ".pytest_cache" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
        $dist = Join-Path $RootDir "frontend\dist"
        if (Test-Path $dist) { Remove-Item -Recurse -Force $dist }
        Write-Host "Clean complete." -ForegroundColor Green
    }

    "docker-build" {
        Write-Host "==> Building Docker images..." -ForegroundColor Green
        Push-Location $RootDir
        try { docker compose build } finally { Pop-Location }
    }

    "docker-up" {
        Write-Host "==> Starting containers via Docker Compose..." -ForegroundColor Green
        Push-Location $RootDir
        try { docker compose up -d } finally { Pop-Location }
    }

    "docker-down" {
        Write-Host "==> Stopping Docker containers..." -ForegroundColor Green
        Push-Location $RootDir
        try { docker compose down } finally { Pop-Location }
    }
}
