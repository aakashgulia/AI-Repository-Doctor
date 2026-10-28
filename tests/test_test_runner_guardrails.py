
from pathlib import Path

import pytest

from app.testing.test_runner import TestRunner


def test_rejects_nonexistent_repository(tmp_path):
    runner = TestRunner()
    missing_path = tmp_path / "missing-repository"

    with pytest.raises(ValueError, match="does not exist"):
        runner._validate_repository(str(missing_path))


def test_rejects_file_as_repository(tmp_path):
    runner = TestRunner()
    file_path = tmp_path / "not-a-repository.txt"
    file_path.write_text("not a directory", encoding="utf-8")

    with pytest.raises(ValueError, match="not a directory"):
        runner._validate_repository(str(file_path))


def test_accepts_existing_directory(tmp_path):
    runner = TestRunner()

    result = runner._validate_repository(str(tmp_path))

    assert result == Path(tmp_path).resolve()


def test_rejects_empty_selected_test_targets(tmp_path):
    runner = TestRunner()

    with pytest.raises(ValueError, match="At least one test target"):
        runner.run_selected(str(tmp_path), ["", "   "])


def test_parses_pytest_results():
    result = TestRunner._parse_results(
        "8 passed, 2 failed, 1 skipped, 1 error in 3.2s",
        return_code=1,
    )

    assert result["passed"] == 8
    assert result["failed"] == 2
    assert result["skipped"] == 1
    assert result["errors"] == 1
    assert result["total"] == 12
    assert result["pass_rate"] == 66.7
    assert result["exit_code"] == 1

def test_rejects_absolute_test_target(tmp_path):
    runner = TestRunner()

    with pytest.raises(
        ValueError,
        match="relative to the repository",
    ):
        runner.run_selected(
            str(tmp_path),
            [str(tmp_path / "test_example.py")],
        )


def test_rejects_parent_directory_traversal(tmp_path):
    runner = TestRunner()

    with pytest.raises(
        ValueError,
        match="path traversal",
    ):
        runner.run_selected(
            str(tmp_path),
            ["../outside/test_example.py"],
        )

def test_rejects_symlink_target_outside_repository(tmp_path):
    runner = TestRunner()

    repository = tmp_path / "repository"
    outside = tmp_path / "outside"
    repository.mkdir()
    outside.mkdir()

    outside_test = outside / "test_external.py"
    outside_test.write_text(
        "def test_external():\n    assert True\n",
        encoding="utf-8",
    )

    link = repository / "external_tests"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this system.")

    with pytest.raises(
        ValueError,
        match="remain inside the repository",
    ):
        runner.run_selected(
            str(repository),
            ["external_tests/test_external.py"],
        )
