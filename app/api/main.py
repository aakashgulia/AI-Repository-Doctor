from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile
import json
import os
import re
import subprocess
import sys
import time

# Prevent git dubious ownership errors on Windows across environments
os.environ.setdefault("GIT_CONFIG_PARAMETERS", "'safe.directory=*'")

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from app.agents.chat_engine import ChatEngine
from app.agents.diagnosis_engine import DiagnosisEngine
from app.analysis.change_service import ChangeAnalysisService
from app.analysis.git_analyzer import GitAnalyzer
from app.core.repository_manager import RepositoryManager
from app.rag.repository_indexer import index_repository
from app.reports.automated_doctor import AutomatedDoctor
from app.testing.test_runner import TestRunner


app = FastAPI(
    title="AI-Powered Repository Doctor",
    description=(
        "AI-powered developer assistant for code diagnosis, "
        "testing, and DevOps."
    ),
    version="1.0.0",
)


# ================================================================
# CORS
# ================================================================

_extra_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5175",
        *_extra_origins,
    ],
    allow_origin_regex=r"^https://.*\.(vercel\.app|onrender\.com|netlify\.app)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


repository_manager = RepositoryManager()


def _seed_demo_repository_if_empty() -> None:
    """Auto-register the bundled sample repository when starting with an empty DB (e.g. cloud deploy)."""
    try:
        if repository_manager.get_saved_repositories():
            return
        project_root = Path(__file__).resolve().parents[2]
        for candidate in (
            project_root / "seed" / "sample-ecommerce-repo.zip",
            project_root / "data" / "sample-ecommerce-repo.zip",
        ):
            if candidate.exists():
                repo = repository_manager.extract_zip_repository(str(candidate))
                try:
                    index_repository(repo.local_path)
                    repository_manager.update_indexing_status(
                        repository_id=repo.id,
                        status="INDEXED",
                    )
                except Exception:
                    pass
                break
    except Exception:
        pass


_seed_demo_repository_if_empty()


# ================================================================
# Request models
# ================================================================



class DiagnoseRequest(BaseModel):
    problem: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Developer problem to diagnose.",
    )
    repository_id: str | None = Field(
        default=None,
        description="Optional repository ID.",
    )

    @field_validator("problem")
    @classmethod
    def validate_problem(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Problem cannot be empty or whitespace.")
        return value


class ChatRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Question about the repository.",
    )
    repository_id: str | None = Field(
        default=None,
        description="Optional repository ID.",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question cannot be empty or whitespace.")
        return value



class RepositoryCreateRequest(BaseModel):
    local_path: str | None = None
    repository_path: str | None = None
    name: str | None = None
    source_type: str = "local"


class ActiveRepositoryRequest(BaseModel):
    repository_id: str


class ChangeAnalysisRequest(BaseModel):
    repository_id: str | None = Field(
        default=None,
        description=(
            "Repository to analyze. "
            "Uses active repository when omitted."
        ),
    )
    from_commit: str = Field(
        ...,
        min_length=1,
        description="Older/source commit.",
    )
    to_commit: str = Field(
        ...,
        min_length=1,
        description="Newer/target commit.",
    )


class TestChangeRequest(BaseModel):
    repository_id: str | None = Field(
        default=None,
        description=(
            "Repository to test. "
            "Uses active repository when omitted."
        ),
    )
    from_commit: str = Field(
        ...,
        min_length=1,
        description="Older/source commit.",
    )
    to_commit: str = Field(
        ...,
        min_length=1,
        description="Newer/target commit.",
    )


class GenerateReportRequest(BaseModel):
    repository_id: str | None = Field(
        default=None,
        description="Repository to generate report for. Uses active repository when omitted.",
    )
    from_commit: str | None = Field(
        default=None,
        description="Older/source commit. Auto-detected from git history if omitted.",
    )
    to_commit: str | None = Field(
        default=None,
        description="Newer/target commit. Auto-detected from git history if omitted.",
    )


class PipelineRunRequest(BaseModel):
    repository_id: str | None = Field(
        default=None,
        description="Repository to run the unified pipeline on. Uses active repository when omitted.",
    )
    problem: str = Field(
        default="Diagnose failing tests, recent changes, and repository health",
        min_length=1,
        max_length=4000,
    )
    auto_reindex: bool = Field(
        default=True,
        description="Re-index repository into vector store before retrieval.",
    )


class ApplyFixRequest(BaseModel):
    repository_id: str | None = Field(
        default=None,
        description="Target repository. Uses active repository when omitted.",
    )
    file: str = Field(..., min_length=1, description="Relative path to the file inside the repository.")
    before: str = Field(..., min_length=1, description="Exact buggy line or snippet to replace.")
    after: str = Field(..., min_length=1, description="Replacement code.")
    line: int | None = Field(default=None, description="Optional 1-indexed line number hint.")
    re_index: bool = Field(default=True, description="Re-index repository after patching.")


# ================================================================
# Health
# ================================================================


@app.get("/")
def root():
    return {
        "service": "AI Repository Doctor API",
        "status": "running",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "repository-doctor",
        "version": app.version,
    }


@app.get("/health/ready")
def health_ready():
    active_repo = repository_manager.get_active_repository()
    return {
        "status": "ready",
        "active_repository_id": active_repo["id"] if active_repo else None,
    }


@app.get("/health/live")
def health_live():
    return {"status": "alive"}


# ================================================================
# Diagnosis
# ================================================================


@app.post("/api/diagnose")
def diagnose(request: DiagnoseRequest):
    try:
        if request.repository_id:
            repository = repository_manager.get_repository(
                request.repository_id
            )
        else:
            repository = repository_manager.get_active_repository()

        if repository is None:
            raise ValueError(
                "No repository selected."
            )

        engine = DiagnosisEngine(
            repository_path=repository.local_path
        )

        result = engine.diagnose(
            request.problem
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Diagnosis failed: {error}",
        ) from error


# ================================================================
# Doctor Chat
# ================================================================


@app.post("/api/chat")
def chat(request: ChatRequest):
    try:
        if request.repository_id:
            repository = repository_manager.get_repository(
                request.repository_id
            )
        else:
            repository = repository_manager.get_active_repository()

        if repository is None:
            raise ValueError(
                "No repository selected."
            )

        engine = ChatEngine(
            repository_path=repository.local_path
        )

        result = engine.ask(
            request.question
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chat failed: {error}",
        ) from error


# ================================================================
# What Changed?
# ================================================================


@app.post("/api/changes")
def analyze_changes(
    request: ChangeAnalysisRequest,
):
    """
    Analyze changes between two commits.

    Pipeline:

        Commit history
            â†“
        Git diff
            â†“
        Changed files
            â†“
        Changed symbols
            â†“
        Dependency / impact analysis
            â†“
        LLM interpretation
    """

    try:
        # ---------------------------------------------------------
        # Resolve repository
        # ---------------------------------------------------------

        if request.repository_id:
            repository = repository_manager.get_repository(
                request.repository_id
            )
        else:
            repository = repository_manager.get_active_repository()

        if repository is None:
            raise ValueError(
                "No repository selected."
            )

        # ---------------------------------------------------------
        # What Changed? requires Git history.
        # ---------------------------------------------------------

        if not repository.git_available:
            raise HTTPException(
                status_code=400,
                detail=(
                    "What Changed? requires a Git repository. "
                    "The selected repository does not have Git history."
                ),
            )

        # ---------------------------------------------------------
        # Deterministic repository evidence
        # ---------------------------------------------------------

        service = ChangeAnalysisService(
            repository_path=repository.local_path
        )

        evidence = service.analyze(
            from_commit=request.from_commit,
            to_commit=request.to_commit,
        )

        # ---------------------------------------------------------
        # LLM interpretation
        # ---------------------------------------------------------

        from app.agents.change_interpreter import (
            ChangeInterpreter,
        )

        interpreter = ChangeInterpreter()

        interpretation = interpreter.interpret(
            evidence
        )

        # ---------------------------------------------------------
        # Final response
        # ---------------------------------------------------------

        return {
            "status": "success",
            "repository": {
                "id": repository.id,
                "name": repository.name,
                "local_path": repository.local_path,
                "source_type": repository.source_type,
                "git_available": repository.git_available,
            },
            "comparison": evidence,
            "interpretation": interpretation[
                "interpretation"
            ],
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Change analysis failed: {error}",
        ) from error
    # ================================================================
# Test My Change
# ================================================================


@app.post("/api/changes/test")
@app.post("/api/test-change")
def test_change(
    request: TestChangeRequest,
):
    """
    Run tests directly related to a Git change.

    Pipeline:

        Git diff
            ↓
        Changed symbols
            ↓
        Impact analysis
            ↓
        Related tests
            ↓
        Targeted pytest execution
    """

    try:
        # ---------------------------------------------------------
        # Resolve repository
        # ---------------------------------------------------------

        if request.repository_id:
            repository = repository_manager.get_repository(
                request.repository_id
            )
        else:
            repository = repository_manager.get_active_repository()

        if repository is None:
            raise ValueError(
                "No repository selected."
            )

        # ---------------------------------------------------------
        # Test My Change requires Git history.
        # ---------------------------------------------------------

        if not repository.git_available:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Test My Change requires a Git repository. "
                    "The selected repository does not have Git history."
                ),
            )

        # ---------------------------------------------------------
        # Analyze the change deterministically.
        # ---------------------------------------------------------

        service = ChangeAnalysisService(
            repository_path=repository.local_path
        )

        evidence = service.analyze(
            from_commit=request.from_commit,
            to_commit=request.to_commit,
        )

        # ---------------------------------------------------------
        # Extract related tests from impact analysis.
        # ---------------------------------------------------------

        related_tests: list[dict] = []

        for symbol_impact in evidence.get(
            "impacts",
            [],
        ):
            for test in symbol_impact.get(
                "related_tests",
                [],
            ):
                related_tests.append(test)

        # ---------------------------------------------------------
        # Remove duplicate pytest targets.
        # ---------------------------------------------------------

        test_targets: list[str] = []
        seen_targets: set[str] = set()

        for test in related_tests:
            file_path = test.get("file_path")
            test_name = test.get("test_name")

            if not file_path or not test_name:
                continue

            target = f"{file_path}::{test_name}"

            if target in seen_targets:
                continue

            seen_targets.add(target)
            test_targets.append(target)

        # ---------------------------------------------------------
        # Run selected tests.
        # ---------------------------------------------------------

        if not test_targets:
            return {
                "status": "success",
                "repository": {
                    "id": repository.id,
                    "name": repository.name,
                    "local_path": repository.local_path,
                    "source_type": repository.source_type,
                    "git_available": repository.git_available,
                },
                "comparison": {
                    "from_commit": request.from_commit,
                    "to_commit": request.to_commit,
                    "changed_files": evidence.get(
                        "changed_files",
                        [],
                    ),
                    "changed_symbols": evidence.get(
                        "changed_symbols",
                        [],
                    ),
                },
                "test_selection": {
                    "strategy": "impact_analysis",
                    "related_tests": [],
                    "selected_tests": [],
                    "count": 0,
                },
                "test_results": {
                    "passed": 0,
                    "failed": 0,
                    "skipped": 0,
                    "errors": 0,
                    "total": 0,
                    "pass_rate": 0.0,
                    "exit_code": 0,
                    "output": (
                        "No directly related tests were identified "
                        "for the changed symbols."
                    ),
                    "selected_tests": [],
                },
            }

        runner = TestRunner()

        results = runner.run_selected(
            repository_path=repository.local_path,
            test_targets=test_targets,
        )

        # ---------------------------------------------------------
        # Final response.
        # ---------------------------------------------------------

        return {
            "status": "success",
            "repository": {
                "id": repository.id,
                "name": repository.name,
                "local_path": repository.local_path,
                "source_type": repository.source_type,
                "git_available": repository.git_available,
            },
            "comparison": {
                "from_commit": request.from_commit,
                "to_commit": request.to_commit,
                "changed_files": evidence.get(
                    "changed_files",
                    [],
                ),
                "changed_symbols": evidence.get(
                    "changed_symbols",
                    [],
                ),
            },
            "test_selection": {
                "strategy": "impact_analysis",
                "related_tests": related_tests,
                "selected_tests": test_targets,
                "count": len(test_targets),
            },
            "test_results": results,
        }

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=408,
            detail=(
                "Targeted test execution timed out after 120 seconds."
            ),
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Test execution failed: {error}",
        ) from error


# ================================================================
# Repository Management
# ================================================================


@app.get("/api/repositories")
def list_repositories():
    try:
        return repository_manager.get_saved_repositories()

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list repositories: {error}",
        ) from error


@app.post("/api/repositories")
def add_repository(
    request: RepositoryCreateRequest,
):
    target_path = request.repository_path or request.local_path
    if not target_path or not target_path.strip():
        raise HTTPException(
            status_code=400,
            detail="Repository path cannot be empty.",
        )

    try:
        repository = repository_manager.add_local_repository(
            repository_path=target_path.strip(),
        )

        return repository

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to add repository: {error}",
        ) from error


@app.post("/api/repositories/upload")
async def upload_repository(
    file: UploadFile = File(...),
):
    """
    Upload a ZIP repository.

    The ZIP is temporarily stored on disk and then handed
    to RepositoryManager for safe extraction and registration.
    """

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file must have a filename.",
        )

    filename = Path(file.filename).name

    if not filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=400,
            detail="Only .zip repository files are supported.",
        )

    temporary_path: Path | None = None

    try:
        with NamedTemporaryFile(
            suffix=".zip",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(
                temporary_file.name
            )

            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                temporary_file.write(chunk)

        repository = repository_manager.extract_zip_repository(
            str(temporary_path)
        )

        return {
            "status": "success",
            "repository": repository,
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to upload repository: {error}",
        ) from error

    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(
                    missing_ok=True
                )
            except Exception:
                pass

        await file.close()


@app.post("/api/repositories/active")
def set_active_repository(
    request: ActiveRepositoryRequest,
):
    try:
        repository = (
            repository_manager.set_active_repository(
                request.repository_id
            )
        )

        return repository

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Failed to set active repository: {error}"
            ),
        ) from error


@app.get("/api/repositories/active")
def get_active_repository():
    try:
        repository = (
            repository_manager.get_active_repository()
        )

        if repository is None:
            return {
                "active_repository": None
            }

        return {
            "active_repository": repository
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Failed to get active repository: {error}"
            ),
        ) from error


@app.get("/api/repositories/{repository_id}/metrics")
def get_repository_metrics(repository_id: str):
    """
    Return live repository metrics for the dashboard.

    Repository metrics are derived from the actual repository:
    - file count and indexed chunk count come from RepositoryManager
    - test results are obtained by running the repository's pytest suite
    """

    try:
        repository = repository_manager.get_repository(repository_id)

        if repository is None:
            raise HTTPException(
                status_code=404,
                detail="Repository not found.",
            )

        stats = repository_manager.get_repository_stats(repository_id)

        if stats is None:
            raise HTTPException(
                status_code=404,
                detail="Repository statistics not found.",
            )

        tests = {
            "passed": 0,
            "failed": 0,
            "total": 0,
            "pass_rate": 0,
            "exit_code": 0,
        }

        repository_path = Path(repository.local_path)

        if repository_path.exists():
            test_files = list(repository_path.rglob("test_*.py"))
            test_files += [
                path
                for path in repository_path.rglob("*_test.py")
                if path not in test_files
            ]

            tests_directory = repository_path / "tests"

            if test_files or tests_directory.exists():
                try:
                    env = {**os.environ, "PYTHONPATH": str(repository_path)}
                    completed = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "pytest",
                            "-q",
                        ],
                        cwd=str(repository_path),
                        capture_output=True,
                        text=True,
                        timeout=60,
                        env=env,
                    )

                    output = (
                        completed.stdout
                        + "\n"
                        + completed.stderr
                    )

                    passed_match = re.search(
                        r"(\d+)\s+passed",
                        output,
                        re.IGNORECASE,
                    )
                    failed_match = re.search(
                        r"(\d+)\s+failed",
                        output,
                        re.IGNORECASE,
                    )
                    error_match = re.search(
                        r"(\d+)\s+errors?",
                        output,
                        re.IGNORECASE,
                    )
                    collected_match = re.search(
                        r"collected (\d+) items",
                        output,
                        re.IGNORECASE,
                    )

                    passed = (
                        int(passed_match.group(1))
                        if passed_match
                        else 0
                    )
                    failed = (
                        int(failed_match.group(1))
                        if failed_match
                        else 0
                    )
                    errors = (
                        int(error_match.group(1))
                        if error_match
                        else 0
                    )

                    # Collection errors (syntax/indentation) are test suite failures
                    if errors > 0:
                        failed += errors

                    total = passed + failed
                    if collected_match:
                        total = max(total, int(collected_match.group(1)))

                    # If total is still 0 or incomplete due to early collection abort,
                    # count test functions defined across the test suite
                    if test_files:
                        test_func_count = 0
                        for tf in test_files:
                            try:
                                content = tf.read_text(encoding="utf-8")
                                test_func_count += len(re.findall(r"def test_", content))
                            except Exception:
                                pass
                        if test_func_count > total:
                            total = test_func_count
                            if completed.returncode != 0 and failed == 0:
                                failed = total - passed

                    tests = {
                        "passed": passed,
                        "failed": failed,
                        "total": total,
                        "pass_rate": (
                            round((passed / total) * 100)
                            if total
                            else 0
                        ),
                        "exit_code": completed.returncode,
                    }

                except subprocess.TimeoutExpired:
                    tests["exit_code"] = -1

                except Exception:
                    tests["exit_code"] = -1

        return {
            "repository_id": repository.id,
            "repository_name": repository.name,
            "tests": tests,
            "repository": {
                "files": stats["file_count"],
                "indexed_chunks": stats["indexed_chunks"],
                "indexing_status": stats["indexing_status"],
                "git_available": stats["git_available"],
            },
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to calculate repository metrics: {error}",
        ) from error


@app.get("/api/repositories/{repository_id}")
def get_repository(
    repository_id: str,
):
    try:
        repository = (
            repository_manager.get_repository(
                repository_id
            )
        )

        if repository is None:
            raise HTTPException(
                status_code=404,
                detail="Repository not found.",
            )

        return repository

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Failed to get repository: {error}"
            ),
        ) from error


@app.post("/api/repositories/{repository_id}/index")
def index_repository_endpoint(
    repository_id: str,
):
    try:
        repository = (
            repository_manager.get_repository(
                repository_id
            )
        )

        if repository is None:
            raise HTTPException(
                status_code=404,
                detail="Repository not found.",
            )

        result = index_repository(
            repository.local_path
        )

        repository_manager.update_indexing_status(
            repository_id=repository_id,
            status="INDEXED",
        )

        return result

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Failed to index repository: {error}"
            ),
        ) from error


@app.delete("/api/repositories/{repository_id}")
def delete_repository(
    repository_id: str,
):
    try:
        result = repository_manager.remove_repository(
            repository_id
        )

        return result

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Failed to remove repository: {error}"
            ),
        ) from error


# ================================================================
# Doctor Reports
# ================================================================

@app.post("/api/reports/generate")
def generate_report(
    request: GenerateReportRequest,
):
    """
    Generate an evidence-backed Automated Doctor report.
    Analyzes git changes, impact, and runs targeted tests.
    """
    try:
        if request.repository_id:
            repository = repository_manager.get_repository(
                request.repository_id
            )
        else:
            repository = repository_manager.get_active_repository()

        if repository is None:
            raise HTTPException(
                status_code=400,
                detail="No repository selected. Please add or select a repository first.",
            )

        if not repository.git_available:
            raise HTTPException(
                status_code=400,
                detail="Automated Doctor report requires a Git repository with commit history.",
            )

        repo_path = repository.local_path
        git_analyzer = GitAnalyzer(repo_path)
        history = git_analyzer.get_commit_history(limit=10)

        from_commit = request.from_commit
        to_commit = request.to_commit

        if not from_commit or not to_commit:
            if len(history) >= 2:
                from_commit = from_commit or history[1].short_hash
                to_commit = to_commit or history[0].short_hash
            elif len(history) == 1:
                from_commit = from_commit or history[0].short_hash
                to_commit = to_commit or history[0].short_hash
            else:
                raise HTTPException(
                    status_code=400,
                    detail="Repository has no commits to analyze.",
                )

        output_dir = Path(__file__).resolve().parents[2] / "reports" / "automated-doctor"
        doctor = AutomatedDoctor(
            repository_path=repo_path,
            output_directory=str(output_dir),
        )

        result = doctor.analyze(
            from_commit=from_commit,
            to_commit=to_commit,
        )

        json_path = doctor.write_json(result)
        md_path = doctor.write_markdown(result)

        markdown_text = md_path.read_text(encoding="utf-8") if md_path.exists() else ""

        return {
            "status": "success",
            "report": result,
            "markdown": markdown_text,
            "json_path": str(json_path),
            "markdown_path": str(md_path),
        }

    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate Doctor report: {error}",
        ) from error


@app.get("/api/reports/latest")
def get_latest_report():
    """
    Get the most recently generated Doctor report if available.
    """
    try:
        output_dir = Path(__file__).resolve().parents[2] / "reports" / "automated-doctor"
        json_file = output_dir / "doctor-report.json"
        md_file = output_dir / "doctor-report.md"

        if not json_file.exists():
            return {
                "status": "empty",
                "report": None,
                "markdown": "",
            }

        report_data = json.loads(json_file.read_text(encoding="utf-8"))
        md_text = md_file.read_text(encoding="utf-8") if md_file.exists() else ""

        return {
            "status": "success",
            "report": report_data,
            "markdown": md_text,
            "json_path": str(json_file),
            "markdown_path": str(md_file),
        }
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load latest Doctor report: {error}",
        ) from error


def _run_repository_tests_summary(repository_path: Path) -> dict:
    """Execute pytest in repository_path and return structured pass/fail metrics."""
    tests = {
        "passed": 0,
        "failed": 0,
        "total": 0,
        "pass_rate": 0,
        "exit_code": 0,
        "output": "",
    }
    if not repository_path.exists():
        return tests

    test_files = list(repository_path.rglob("test_*.py"))
    test_files += [
        path for path in repository_path.rglob("*_test.py") if path not in test_files
    ]
    tests_directory = repository_path / "tests"
    if not (test_files or tests_directory.exists()):
        return tests

    try:
        env = {**os.environ, "PYTHONPATH": str(repository_path)}
        completed = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=str(repository_path),
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
        output = completed.stdout + "\n" + completed.stderr
        passed_match = re.search(r"(\d+)\s+passed", output, re.IGNORECASE)
        failed_match = re.search(r"(\d+)\s+failed", output, re.IGNORECASE)
        error_match = re.search(r"(\d+)\s+errors?", output, re.IGNORECASE)
        collected_match = re.search(r"collected (\d+) items", output, re.IGNORECASE)

        passed = int(passed_match.group(1)) if passed_match else 0
        failed = int(failed_match.group(1)) if failed_match else 0
        errors = int(error_match.group(1)) if error_match else 0
        if errors > 0:
            failed += errors

        total = passed + failed
        if collected_match:
            total = max(total, int(collected_match.group(1)))

        if test_files:
            test_func_count = 0
            for tf in test_files:
                try:
                    test_func_count += len(re.findall(r"def test_", tf.read_text(encoding="utf-8")))
                except Exception:
                    pass
            if test_func_count > total:
                total = test_func_count
                if completed.returncode != 0 and failed == 0:
                    failed = total - passed

        tests = {
            "passed": passed,
            "failed": failed,
            "total": total,
            "pass_rate": round((passed / total) * 100) if total else 0,
            "exit_code": completed.returncode,
            "output": output.strip(),
        }
    except subprocess.TimeoutExpired:
        tests["exit_code"] = -1
    except Exception:
        tests["exit_code"] = -1

    return tests


# ================================================================
# Unified Retrieval + Automation Pipeline & Auto-Patcher
# ================================================================


@app.post("/api/pipeline/run")
def run_unified_pipeline(request: PipelineRunRequest):
    """
    Execute the integrated retrieval + automation pipeline across multiple tools:
      1. RepositoryIndexer (Vector Store Sync)
      2. GitAnalyzer + ChangeAnalysisService (Commit & Impact Analysis)
      3. DiagnosisEngine (RAG Code Retrieval + Live Pytest + Fix Synthesis)
      4. TestRunner Summary (Full Suite Pass/Fail Verification)
      5. AutomatedDoctor Report (JSON + Markdown Audit Generation)
    """
    try:
        repository = (
            repository_manager.get_repository(request.repository_id)
            if request.repository_id
            else repository_manager.get_active_repository()
        )
        if repository is None:
            raise HTTPException(status_code=400, detail="No repository selected.")

        repo_path = Path(repository.local_path)
        tool_trace: list[dict] = []

        # Step 1: Vector Store Indexing (RAG)
        t0 = time.perf_counter()
        chunks_indexed = 0
        if request.auto_reindex or repository.indexing_status != "INDEXED":
            idx_res = index_repository(repository.local_path)
            chunks_indexed = int(idx_res.get("chunks_indexed", 0) or 0)
            repository_manager.update_indexing_status(repository_id=repository.id, status="INDEXED")
        tool_trace.append({
            "step": 1,
            "tool": "RAG Repository Indexer",
            "status": "done",
            "summary": f"Vector index synced ({chunks_indexed} chunks)" if chunks_indexed else "Vector index ready",
            "duration_ms": round((time.perf_counter() - t0) * 1000),
        })

        # Step 2: Git & Impact Analysis (Automation)
        t1 = time.perf_counter()
        change_summary = None
        from_commit = None
        to_commit = None
        if repository.git_available:
            try:
                git_analyzer = GitAnalyzer(repository.local_path)
                history = git_analyzer.get_commit_history(limit=5)
                if len(history) >= 2:
                    from_commit = history[1].short_hash
                    to_commit = history[0].short_hash
                elif len(history) == 1:
                    from_commit = history[0].short_hash
                    to_commit = history[0].short_hash
                if from_commit and to_commit:
                    change_service = ChangeAnalysisService(repository_path=repository.local_path)
                    change_summary = change_service.analyze(from_commit=from_commit, to_commit=to_commit)
                    changed_files = change_summary.get("changed_files", [])
                    tool_trace.append({
                        "step": 2,
                        "tool": "Git & AST Impact Analyzer",
                        "status": "done",
                        "summary": f"Analyzed {from_commit}..{to_commit} ({len(changed_files)} changed files)",
                        "duration_ms": round((time.perf_counter() - t1) * 1000),
                    })
                else:
                    tool_trace.append({
                        "step": 2,
                        "tool": "Git & AST Impact Analyzer",
                        "status": "skipped",
                        "summary": "No commits found in repository",
                        "duration_ms": round((time.perf_counter() - t1) * 1000),
                    })
            except Exception as git_err:
                tool_trace.append({
                    "step": 2,
                    "tool": "Git & AST Impact Analyzer",
                    "status": "skipped",
                    "summary": f"Skipped git diff ({git_err})",
                    "duration_ms": round((time.perf_counter() - t1) * 1000),
                })
        else:
            tool_trace.append({
                "step": 2,
                "tool": "Git & AST Impact Analyzer",
                "status": "skipped",
                "summary": "Local directory mode (no .git history)",
                "duration_ms": round((time.perf_counter() - t1) * 1000),
            })

        # Step 3: Diagnosis + RAG Retrieval + Live Pytest
        t2 = time.perf_counter()
        engine = DiagnosisEngine(repository_path=repository.local_path)
        diagnosis_result = engine.diagnose(request.problem)
        retrieval_matches = diagnosis_result.get("retrieval_matches", [])
        tool_trace.append({
            "step": 3,
            "tool": "RAG Retrieval & Diagnosis Engine",
            "status": "done",
            "summary": (
                f"Retrieved {len(retrieval_matches)} chunks; "
                f"{diagnosis_result.get('confidence', 0)}% confidence diagnosis"
            ),
            "duration_ms": round((time.perf_counter() - t2) * 1000),
        })

        # Step 4: Full Pytest Suite Metrics
        t3 = time.perf_counter()
        tests_summary = _run_repository_tests_summary(repo_path)
        tool_trace.append({
            "step": 4,
            "tool": "Pytest Verification Runner",
            "status": "warning" if tests_summary["failed"] > 0 else "done",
            "summary": f"{tests_summary['passed']}/{tests_summary['total']} passing ({tests_summary['pass_rate']}%)",
            "duration_ms": round((time.perf_counter() - t3) * 1000),
        })

        # Step 5: Automated Doctor Report Generation
        t4 = time.perf_counter()
        report_paths = {}
        if repository.git_available and from_commit and to_commit:
            try:
                output_dir = Path(__file__).resolve().parents[2] / "reports" / "automated-doctor"
                doctor = AutomatedDoctor(repository_path=repository.local_path, output_directory=str(output_dir))
                auto_res = doctor.analyze(from_commit=from_commit, to_commit=to_commit)
                auto_res["diagnosis"] = {
                    "root_cause": diagnosis_result.get("diagnosis"),
                    "code_fix": diagnosis_result.get("code_fix"),
                    "confidence": diagnosis_result.get("confidence"),
                    "retrieval_matches": retrieval_matches,
                }
                json_path = doctor.write_json(auto_res)
                md_path = doctor.write_markdown(auto_res)
                report_paths = {"json_path": str(json_path), "markdown_path": str(md_path)}
            except Exception:
                report_paths = {}

        tool_trace.append({
            "step": 5,
            "tool": "Automated Doctor Reporter",
            "status": "done" if report_paths else "skipped",
            "summary": "Saved JSON & Markdown audit report" if report_paths else "Report summary prepared in memory",
            "duration_ms": round((time.perf_counter() - t4) * 1000),
        })

        return {
            "status": "success",
            "repository": {
                "id": repository.id,
                "name": repository.name,
                "local_path": repository.local_path,
            },
            "tool_trace": tool_trace,
            "tests": tests_summary,
            "diagnosis": diagnosis_result,
            "retrieval_matches": retrieval_matches,
            "change_analysis": change_summary,
            "report_paths": report_paths,
        }

    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unified pipeline execution failed: {error}",
        ) from error


@app.post("/api/fix/apply")
def apply_code_fix(request: ApplyFixRequest):
    """
    Apply a diagnosed code fix to the repository, re-run pytest to verify,
    and re-index the repository in ChromaDB.
    """
    try:
        repository = (
            repository_manager.get_repository(request.repository_id)
            if request.repository_id
            else repository_manager.get_active_repository()
        )
        if repository is None:
            raise HTTPException(status_code=400, detail="No repository selected.")

        repo_root = Path(repository.local_path).resolve()
        rel_clean = request.file.strip().lstrip("/\\")
        if ".." in Path(rel_clean).parts:
            raise HTTPException(status_code=400, detail="Invalid file path.")

        target_file = (repo_root / rel_clean).resolve()
        if repo_root not in target_file.parents and target_file != repo_root:
            raise HTTPException(status_code=400, detail="File path must stay inside the active repository.")
        if not target_file.exists() or not target_file.is_file():
            raise HTTPException(status_code=404, detail=f"Target file not found: {rel_clean}")

        tool_trace: list[dict] = []

        # Step 1: Patch File
        t0 = time.perf_counter()
        original_text = target_file.read_text(encoding="utf-8")
        lines = original_text.splitlines()
        before_stripped = request.before.strip()
        after_stripped = request.after.strip()
        patched = False
        patched_line = request.line

        if request.line and 1 <= request.line <= len(lines):
            target_idx = request.line - 1
            if before_stripped in lines[target_idx]:
                indent = lines[target_idx][: len(lines[target_idx]) - len(lines[target_idx].lstrip())]
                if lines[target_idx].strip() == before_stripped:
                    lines[target_idx] = f"{indent}{after_stripped}"
                else:
                    lines[target_idx] = lines[target_idx].replace(before_stripped, after_stripped, 1)
                patched = True

        if not patched:
            for idx, line_text in enumerate(lines):
                if line_text.strip() == before_stripped or before_stripped in line_text:
                    indent = line_text[: len(line_text) - len(line_text.lstrip())]
                    if line_text.strip() == before_stripped:
                        lines[idx] = f"{indent}{after_stripped}"
                    else:
                        lines[idx] = line_text.replace(before_stripped, after_stripped, 1)
                    patched = True
                    patched_line = idx + 1
                    break

        if not patched and request.before in original_text:
            updated_text = original_text.replace(request.before, request.after, 1)
            target_file.write_text(updated_text, encoding="utf-8")
            patched = True
        elif patched:
            trailing_newline = "\n" if original_text.endswith("\n") else ""
            target_file.write_text("\n".join(lines) + trailing_newline, encoding="utf-8")

        if not patched:
            raise HTTPException(
                status_code=400,
                detail=f"Could not locate target snippet in {rel_clean}. The file may have already been modified.",
            )

        tool_trace.append({
            "step": 1,
            "tool": "Auto-Patcher",
            "status": "done",
            "summary": f"Patched {rel_clean}" + (f" (Line {patched_line})" if patched_line else ""),
            "duration_ms": round((time.perf_counter() - t0) * 1000),
        })

        # Step 2: Re-run Pytest Verification
        t1 = time.perf_counter()
        tests_summary = _run_repository_tests_summary(repo_root)
        tool_trace.append({
            "step": 2,
            "tool": "Pytest Verification Runner",
            "status": "done" if tests_summary["failed"] == 0 and tests_summary["total"] > 0 else "warning",
            "summary": f"{tests_summary['passed']}/{tests_summary['total']} tests passing ({tests_summary['pass_rate']}%)",
            "duration_ms": round((time.perf_counter() - t1) * 1000),
        })

        # Step 3: Re-index Vector Store
        t2 = time.perf_counter()
        chunks_indexed = 0
        if request.re_index:
            try:
                idx_res = index_repository(repository.local_path)
                chunks_indexed = int(idx_res.get("chunks_indexed", 0) or 0)
                repository_manager.update_indexing_status(repository_id=repository.id, status="INDEXED")
            except Exception:
                pass
        tool_trace.append({
            "step": 3,
            "tool": "RAG Repository Indexer",
            "status": "done",
            "summary": f"Re-indexed {chunks_indexed} chunks into vector store",
            "duration_ms": round((time.perf_counter() - t2) * 1000),
        })

        return {
            "status": "success",
            "file": rel_clean,
            "line": patched_line,
            "tests": tests_summary,
            "tool_trace": tool_trace,
        }

    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to apply fix: {error}",
        ) from error
