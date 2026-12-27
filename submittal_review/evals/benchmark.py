"""AEC-Bench submittal cases, scored by the benchmark's own script.

The answer keys sit in the downloaded folder. Only the expected outcome is read from them, because three case names do
not match it. The expected findings are never loaded: the script is run as it is, and only its score comes back.
"""

import io
import json
import re
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from submittal_review.evals.cases import Case
from submittal_review.evals.fetch import AGENT, download
from submittal_review.evals.metrics import raised
from submittal_review.models import Finding, Outcome

COMMIT = "3f50ae80516422138ea643236cf145f978245cbb"  # the version these results refer to
SOURCE = f"https://codeload.github.com/nomic-ai/aec-bench/tar.gz/{COMMIT}"
TASKS = "tasks/intraproject/submittal-review/"


def fetch(cache: Path) -> None:
    folder = cache / "aec-bench-tasks"
    if not folder.exists():
        request = urllib.request.Request(SOURCE, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (fixed https address)
            archive = tarfile.open(fileobj=io.BytesIO(response.read()))
        for member in archive.getmembers():
            _, _, inside = member.name.partition("/")
            if inside.startswith(TASKS) and member.isfile():
                member.name = inside.removeprefix(TASKS)
                archive.extract(member, folder, filter="data")
    for task in _tasks(cache):
        for item in _manifest(task):
            download(item["key"], cache / "aec-bench" / item["key"].split("/submittal-review/")[1])


def cases(cache: Path, level: str = "all") -> list[Case]:
    found = []
    for task in _tasks(cache):
        if level not in ("all", task.name.split("-")[0]):
            continue
        files = {item["dest"]: cache / "aec-bench" / item["key"].split("/submittal-review/")[1]
                 for item in _manifest(task)}  # fmt: skip
        text = (task / "instruction.md").read_text()
        outcome = json.loads((task / "gt.json").read_text())["expected_determination"]
        found.append(
            Case(
                id=task.name,
                spec=files["spec.pdf"],
                submittal=files["submittal.pdf"],
                drawings=files.get("drawings.pdf"),
                section=re.search(r"Section\s+(\d{2} ?\d{2} ?\d{2}(?:\.\d{2})?)", text)[1],
                product=re.search(r"submittal for (?:the |a |an )?(.+?) at `", text)[1],
                expected_outcome=Outcome(outcome),
                task_dir=task,
            )  # fmt: skip
        )
    return found


def output_lines(findings: list[Finding]) -> list[dict]:
    """The answer in the benchmark's format: the findings a reviewer would be asked to act on."""
    return [
        {
            "status": f.status.value, "spec_clause": f.clause, "requirement": f.name,
            "title": " ".join([f.reason, *(f'"{c.quote}"' for c in f.citations)]),
        }
        for f in raised(findings)
    ]  # fmt: skip


def official_score(task_dir: Path, findings: list[Finding]) -> float:
    """Run the case's own test.sh, with its two fixed paths pointed at a temporary folder."""
    with tempfile.TemporaryDirectory() as folder:
        output, reward = Path(folder) / "output.jsonl", Path(folder) / "reward.json"
        output.write_text("".join(json.dumps(line) + "\n" for line in output_lines(findings)))
        script = (task_dir / "tests" / "test.sh").read_text()
        if "/workspace/output.jsonl" not in script or "/logs/verifier/reward.json" not in script:
            raise RuntimeError(f"the scorer of {task_dir.name} is not the one this code knows")
        script = script.replace("/workspace/output.jsonl", str(output)).replace(
            "/logs/verifier/reward.json", str(reward)
        )
        # Its printout names the expected findings, so it is thrown away.
        subprocess.run(["bash", "-c", script], check=True, capture_output=True, timeout=60)
        return float(json.loads(reward.read_text())["reward"])


def _tasks(cache: Path) -> list[Path]:
    return sorted(p.parent for p in (cache / "aec-bench-tasks").glob("*/instruction.md"))


def _manifest(task: Path) -> list[dict]:
    lines = (task / "environment" / "manifest.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]
