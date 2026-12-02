# 🩺 AI Repository Doctor

[![CI](https://github.com/aakash-gulia/AI-Repository-Doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/aakash-gulia/AI-Repository-Doctor/actions/workflows/ci.yml)
[![Automated Doctor](https://github.com/aakash-gulia/AI-Repository-Doctor/actions/workflows/automated-doctor.yml/badge.svg)](https://github.com/aakash-gulia/AI-Repository-Doctor/actions/workflows/automated-doctor.yml)
[![Docker Build](https://github.com/aakash-gulia/AI-Repository-Doctor/actions/workflows/docker-build.yml/badge.svg)](https://github.com/aakash-gulia/AI-Repository-Doctor/actions/workflows/docker-build.yml)
[![Python Version](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=black)](https://react.dev/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED.svg?logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An intelligent, full-stack developer assistant and automated DevOps platform that diagnoses bugs, analyzes change blast radiuses, semantically indexes codebases with RAG, and intercepts regressions in CI/CD before they hit production.

---

## 🌟 Key Capabilities

- **🔍 AI-Powered Problem Diagnosis**: Analyzes errors, stack traces, and developer bug reports against repository context using Groq LLMs with safety guardrails and evidence-backed confidence scoring.
- **💬 Repository Chat & RAG Retrieval**: Ask questions about your architecture, functions, and flow. Indexes codebases using AST-based chunking and persistent Chroma vector stores.
- **💥 Blast Radius & Impact Analysis**: Inspects Git diffs to detect changed symbols, modified callers, downstream dependencies, and impacted test suites.
- **🧪 Selective Test Runner**: Automatically runs only the tests affected by code modifications, providing rapid feedback while enforcing security guardrails against path traversals.
- **🤖 Automated Doctor CI/CD**: Seamless GitHub Actions workflow that executes on pull requests and pushes, detecting regressions and generating detailed Markdown and JSON reports directly into GitHub Job Summaries.
- **🐳 Production-Grade Containerization**: Multi-stage, non-root Docker images for both backend and frontend, orchestrated with Docker Compose and Nginx reverse proxying.

---

## 🏗️ System Architecture

```text
  ┌──────────────────────────────────────────────────────────────┐
  │                 React 19 + Tailwind Frontend                │
  │     (Dashboard, Diagnosis, Chat, What Changed, Reports)     │
  └──────────────────────────────┬───────────────────────────────┘
                                 │ HTTP / JSON
                                 ▼
  ┌──────────────────────────────────────────────────────────────┐
  │                   FastAPI Backend Gateway                    │
  │           (Health, Guardrails, Repositories, APIs)           │
  └───────┬──────────────────────┬──────────────────────┬────────┘
          │                      │                      │
          ▼                      ▼                      ▼
  ┌───────────────┐      ┌───────────────┐      ┌───────────────┐
  │  RAG & Chroma │      │  Git & Impact │      │  Selective    │
  │  Vector Store │      │   Analyzer    │      │  Test Runner  │
  └───────┬───────┘      └───────┬───────┘      └───────┬───────┘
          │                      │                      │
          └──────────────────────┼──────────────────────┘
                                 ▼
                 ┌───────────────────────────────┐
                 │       Groq LLM Service        │
                 │   (Llama 3.3 / GPT-OSS 120B)  │
                 └───────────────────────────────┘
```

---

## 🚀 DevOps & Tooling Stack

| Category | Tooling & Implementation |
|---|---|
| **Containerization** | Multi-stage `Dockerfile` (Python 3.12 slim non-root), `frontend/Dockerfile` (Node 20 build + Nginx Alpine), `docker-compose.yml` |
| **CI/CD Pipelines** | GitHub Actions (`ci.yml`, `automated-doctor.yml`, `docker-build.yml`, `security-scan.yml`) |
| **Code Quality** | Ruff, compileall, Pre-commit hooks (`.pre-commit-config.yaml`), Pytest |
| **Developer Helpers** | Cross-platform PowerShell automation (`dev.ps1`) and UNIX `Makefile` |
| **Configuration** | Centralized `pyproject.toml`, `.env.example`, `pytest.ini` |

---

## ⚡ Quick Start

### Option 1: Docker Compose (Recommended)

1. **Clone the repository**:
   ```bash
   git clone https://github.com/aakash-gulia/AI-Repository-Doctor.git
   cd AI-Repository-Doctor
   ```

2. **Configure environment**:
   ```bash
   cp .env.example .env
   # Add your GROQ_API_KEY inside .env
   ```

3. **Start all services**:
   ```bash
   docker compose up -d
   ```

   - **Frontend UI**: [http://localhost:5173](http://localhost:5173) (or [http://localhost:80](http://localhost:80))
   - **Backend API**: [http://localhost:8000/docs](http://localhost:8000/docs)
   - **Health Check**: [http://localhost:8000/health](http://localhost:8000/health)

4. **Stop containers**:
   ```bash
   docker compose down
   ```

---

### Option 2: Native Local Development

#### Prerequisites
- Python 3.11+
- Node.js 20+ and npm
- Git

#### Windows (using `dev.ps1`)
```powershell
# 1. Install dependencies
.\dev.ps1 install

# 2. Run test suite
.\dev.ps1 test

# 3. Start Backend (in terminal 1)
.\dev.ps1 backend

# 4. Start Frontend (in terminal 2)
.\dev.ps1 frontend
```

#### Linux / macOS (using `Makefile`)
```bash
# 1. Install dependencies
make install

# 2. Run test suite
make test

# 3. Start Backend
uvicorn app.api.main:app --host 127.0.0.1 --port 8000 --reload

# 4. Start Frontend
cd frontend && npm run dev
```

---

## ⚙️ Environment Variables

Create a `.env` file in the root directory (based on `.env.example`):

| Variable | Required | Default | Description |
|---|---|---|---|
| `GROQ_API_KEY` | **Yes** | — | Groq API Key for LLM diagnosis and chat |
| `GROQ_MODEL` | No | `llama-3.3-70b-versatile` | LLM model identifier |
| `API_HOST` | No | `0.0.0.0` | API bind address |
| `API_PORT` | No | `8000` | API port |
| `DATA_DIR` | No | `data` | Base directory for repositories and vector database |
| `VITE_API_BASE` | No | `http://127.0.0.1:8000` | Backend API URL for frontend client |

---

## 🧪 Testing & Quality Assurance

Run the test suite with Pytest:
```bash
# Using Python
pytest

# Using PowerShell runner
.\dev.ps1 test

# Using Makefile
make test
```

### Pre-commit Hooks
Set up automated pre-commit checks:
```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

---

## 📊 API Overview

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health status |
| `GET` | `/health/ready` | Readiness probe and active repo status |
| `GET` | `/health/live` | Liveness probe |
| `POST` | `/api/diagnose` | AI bug diagnosis with confidence score |
| `POST` | `/api/chat` | RAG-powered repository chat |
| `POST` | `/api/changes` | Git diff and blast radius impact analysis |
| `POST` | `/api/test-change` | Selective test execution on impacted targets |
| `GET` | `/api/repositories` | List managed repositories |
| `POST` | `/api/repositories/upload` | Upload repository archive (.zip) |
| `POST` | `/api/repositories/{id}/index`| Build semantic vector index |

---

## 👥 Author

**Aakash Gulia**
- Email: aakash.gulia.23cse@bmu.edu.in
- Project: AI-Repository-Doctor
