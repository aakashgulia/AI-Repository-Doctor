
import json

import pytest

from app.agents.diagnosis_engine import DiagnosisEngine


def test_rejects_whitespace_only_problem():
    with pytest.raises(ValueError, match="cannot be empty"):
        DiagnosisEngine._validate_problem("   \n\t ")


def test_rejects_conversational_input():
    with pytest.raises(ValueError, match="Please describe"):
        DiagnosisEngine._validate_problem("hello")


def test_rejects_non_string_problem():
    with pytest.raises(ValueError, match="must be a text description"):
        DiagnosisEngine._validate_problem(None)


def test_confidence_uses_available_evidence():
    confidence = DiagnosisEngine._calculate_confidence(
        affected_files=["app/main.py"],
        evidence=["A relevant function was found."],
    )
    assert confidence == 80


def test_confidence_is_capped_at_100():
    confidence = DiagnosisEngine._calculate_confidence(
        affected_files=["a.py", "b.py"],
        evidence=["one", "two", "three", "four", "five"],
    )
    assert confidence == 100

def test_rejects_invalid_llm_json(monkeypatch):
    class FakeContextBuilder:
        def build_context(self, query, top_k=5):
            return "Repository evidence: app/main.py"

    class FakeLLM:
        def generate(self, **kwargs):
            return "This is not valid JSON"

    engine = DiagnosisEngine.__new__(DiagnosisEngine)
    engine.context_builder = FakeContextBuilder()
    engine.llm = FakeLLM()

    result = engine.diagnose("Why does this function fail?")

    assert result["status"] == "success"
    assert result["diagnosis"] == "This is not valid JSON"
    assert result["risk"] == "MEDIUM"
    assert result["affected_files"] == []
    assert result["evidence"] == []



def test_handles_non_list_llm_fields():
    response = {
        "root_cause": "A missing value may cause the failure.",
        "affected_files": "app/main.py",
        "evidence": "Missing value check",
        "recommendations": "Add validation",
        "risk": "INVALID",
    }

    class FakeContextBuilder:
        def build_context(self, query, top_k=5):
            return "Repository evidence: app/main.py"

    class FakeLLM:
        def generate(self, **kwargs):
            return json.dumps(response)

    engine = DiagnosisEngine.__new__(DiagnosisEngine)
    engine.context_builder = FakeContextBuilder()
    engine.llm = FakeLLM()

    result = engine.diagnose("Why does this function fail?")

    assert result["affected_files"] == []
    assert result["evidence"] == []
    assert result["recommendations"] == []
    assert result["risk"] == "MEDIUM"
