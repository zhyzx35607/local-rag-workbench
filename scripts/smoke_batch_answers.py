"""Run the offline batch-answer demo and open its HTML answer pack."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTION_SET = ROOT / "examples" / "batch_answers" / "questions.yaml"
DEMO_COLLECTION = ROOT / "examples" / "batch_answers" / "demo"
REPORT = Path(tempfile.gettempdir()) / "batch-answers-smoke.html"


def main() -> None:
    with tempfile.TemporaryDirectory(prefix=".batch-answers-smoke-", dir=ROOT) as temporary_directory:
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(Path(temporary_directory) / "collections.sqlite3")
        for key in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(key, None)

        command = [
            sys.executable,
            "-m",
            "rag_workbench.batch_answers",
            "run",
            str(QUESTION_SET),
            "--collection",
            str(DEMO_COLLECTION),
            "--offline",
            "--export",
            str(REPORT),
        ]
        subprocess.run(command, cwd=ROOT, env=environment, check=True)

    if not REPORT.is_file():
        raise RuntimeError(f"The CLI did not create {REPORT}")
    webbrowser.open(REPORT.as_uri())
    print(f"Opened {REPORT}")


if __name__ == "__main__":
    main()
