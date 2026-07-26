import json
from pathlib import Path

import mcp_server


def test_flag_issue_reuses_review_id_from_environment(tmp_path, monkeypatch):
    issues_file = tmp_path / "issues.json"
    monkeypatch.setattr(mcp_server, "ISSUES_FILE", issues_file)
    monkeypatch.setenv("CODEGUARD_REVIEW_ID", "REVIEW-TEST-001")

    sample_file = tmp_path / "sample.py"
    sample_file.write_text("print('hello')\n", encoding="utf-8")

    result = mcp_server.flag_issue(
        project_path=str(tmp_path),
        file_path="sample.py",
        severity="high",
        category="resource_management",
        description="Connection not closed",
        evidence="The connection is opened without close().",
        line_number=1,
    )

    assert result["status"] == "success"

    issues = json.loads(issues_file.read_text(encoding="utf-8"))
    assert len(issues) == 1
    assert issues[0]["review_id"] == "REVIEW-TEST-001"


def test_read_file_extracts_notebook_markdown_and_code(tmp_path):
    notebook_path = tmp_path / "example.ipynb"
    notebook_path.write_text(
        json.dumps(
            {
                "cells": [
                    {
                        "cell_type": "markdown",
                        "source": ["# Title\n", "Some intro\n"],
                    },
                    {
                        "cell_type": "code",
                        "source": ["print('hi')\n"],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    result = mcp_server.read_file(
        project_path=str(tmp_path),
        file_path="example.ipynb",
    )

    assert "Notebook:" in result
    assert "Markdown Cell" in result
    assert "# Title" in result
    assert "Code Cell" in result
    assert "print('hi')" in result


def test_duplicate_detection_requires_category_change(tmp_path, monkeypatch):
    issues_file = tmp_path / "issues.json"
    monkeypatch.setattr(mcp_server, "ISSUES_FILE", issues_file)

    sample_file = tmp_path / "sample.py"
    sample_file.write_text("x = 1\n", encoding="utf-8")

    first = mcp_server.flag_issue(
        project_path=str(tmp_path),
        file_path="sample.py",
        severity="medium",
        category="runtime_error",
        description="Undefined variable",
        evidence="The variable is referenced before assignment.",
        line_number=1,
    )

    second = mcp_server.flag_issue(
        project_path=str(tmp_path),
        file_path="sample.py",
        severity="medium",
        category="runtime_error",
        description="Undefined variable",
        evidence="The variable is referenced before assignment.",
        line_number=1,
    )

    third = mcp_server.flag_issue(
        project_path=str(tmp_path),
        file_path="sample.py",
        severity="medium",
        category="logic_error",
        description="Undefined variable",
        evidence="The variable is referenced before assignment.",
        line_number=1,
    )

    assert first["status"] == "success"
    assert second["status"] == "duplicate"
    assert third["status"] == "success"
    issues = json.loads(issues_file.read_text(encoding="utf-8"))
    assert len(issues) == 2
