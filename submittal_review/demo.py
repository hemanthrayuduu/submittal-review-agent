"""The recorded demo: the made-up reviews of two projects, saved as files the screens can read without a server.

The real app runs them, with the gate's recorded answers in place of a model. So the demo shows what the tool really
said, costs nothing to build, and stops building when the recording is out of date.
"""

import json
import shutil
import time
from pathlib import Path

from fastapi.testclient import TestClient

from submittal_review.api.app import create_app
from submittal_review.config import Settings
from submittal_review.documents import Document
from submittal_review.evals import gate
from submittal_review.llm import Recorder

# The numbers of the library's reviews stay as they were, so old links still open the same review.
PROJECTS = (
    ("library", "Riverbend Branch Library", "gate.json", 1),
    ("distribution-center", "Kestrel Flats Distribution Center", "gate-distribution-center.json", 9),
)


def build(out: Path, given: Settings) -> None:
    """Write demo.json and the PDFs into `out`."""
    chosen = given.model_copy(update={"embeddings": False})
    out.mkdir(parents=True, exist_ok=True)
    projects, pdfs, reviews, highlights, names = [], {}, {}, {}, {}
    for key, title, scores, first in PROJECTS:
        folder = gate.PROJECTS[key]
        cases = gate.load(folder)
        recorded = json.loads((chosen.results_dir / scores).read_text())["written"]
        books = {"spec": cases[0].spec, "drawings": cases[0].drawings}
        server = create_app(chosen, provider=Recorder(folder / "answers.jsonl"))
        with TestClient(server) as app:
            project = _ok(app.post("/api/projects", data={"name": title}, files=_files(books)))["id"]
            names[project] = key
            for number, case in enumerate(cases, first):
                name = f"review-{number}"  # the case's own name says how it should end
                pdfs[name] = case.submittal
                chosen.read_drawings = case.read_drawings
                _say_the_product(server.state.shared.runs, case.product)
                sent = _files({"submittal": case.submittal}, called=f"submittal-{number}.pdf")
                made = _ok(app.post(f"/api/projects/{project}/reviews", data={"section": case.section}, files=sent))
                names[made["id"]] = name
                pdfs |= {f"{name}-{doc}": path for doc, path in books.items()}  # small, so each review has its own
                reviews[name] = _finished(app, made["id"])
                highlights[name] = {
                    f["requirement_id"]: _ok(app.get(f"/api/reviews/{made['id']}/highlights/{f['requirement_id']}"))
                    for f in reviews[name]["findings"]
                }
            found = _ok(app.get(f"/api/projects/{project}"))
            evals = _ok(app.get("/api/evals"))
        found["created_at"] = recorded
        for review in found["reviews"]:
            review["created_at"] = recorded
        projects.insert(0, found)  # the newest project comes first, as in the app

    pages = {name: _pages(path) for name, path in pdfs.items()}
    text = json.dumps(
        {"projects": projects, "reviews": reviews, "highlights": highlights, "pages": pages, "evals": evals}
    )
    for id, name in names.items():
        text = text.replace(id, name)
    (out / "demo.json").write_text(text)
    for name, path in pdfs.items():
        shutil.copyfile(path, out / f"{name}.pdf")


def _say_the_product(runs, product: str) -> None:
    """The recording was made with the product's name given. The app has no field for it, so it is added here."""
    first_state = type(runs)._first_state

    async def with_product(record: dict) -> dict:
        return await first_state(runs, record) | {"stated_product": product}

    runs._first_state = with_product


def _files(paths: dict[str, Path], called: str = "") -> dict:
    return {field: (called or path.name, path.read_bytes(), "application/pdf") for field, path in paths.items()}


def _ok(answer) -> dict | list:
    if answer.is_error:
        raise RuntimeError(f"The app refused a step of the demo: {answer.text}")
    return answer.json()


def _finished(app: TestClient, id: str, seconds: float = 60) -> dict:
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        review = _ok(app.get(f"/api/reviews/{id}"))
        if review["status"] == "waiting":
            return review
        if review["status"] != "running":
            raise RuntimeError(f"A recorded review did not finish: {review['error']}")
        time.sleep(0.05)
    raise RuntimeError("A recorded review took too long.")


def _pages(path: Path) -> dict[int, str]:
    document = Document.open(path)
    return {n: " ".join(document.text(n).split()) for n in range(1, document.page_count + 1)}
