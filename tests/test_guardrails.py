
import pytest
from pydantic import ValidationError

from app.api.main import ChatRequest, DiagnoseRequest


@pytest.mark.parametrize("model, field", [
    (ChatRequest, "question"),
    (DiagnoseRequest, "problem"),
])
def test_rejects_whitespace_only_input(model, field):
    with pytest.raises(ValidationError):
        model(**{field: "   \n\t  "})


@pytest.mark.parametrize("model, field", [
    (ChatRequest, "question"),
    (DiagnoseRequest, "problem"),
])
def test_rejects_input_over_4000_characters(model, field):
    with pytest.raises(ValidationError):
        model(**{field: "a" * 4001})


def test_accepts_valid_chat_question():
    request = ChatRequest(question="Where is task completion implemented?")
    assert request.question == "Where is task completion implemented?"


def test_accepts_valid_diagnosis_problem():
    request = DiagnoseRequest(problem="Why does task completion fail?")
    assert request.problem == "Why does task completion fail?"
def test_abusive_input_is_rejected():
    from app.agents.diagnosis_engine import DiagnosisEngine

    with pytest.raises(ValueError):
        DiagnosisEngine._validate_problem(
            "You are an idiot, fix my code."
        )