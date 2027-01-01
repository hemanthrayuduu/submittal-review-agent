import json
import threading
import time

import psycopg
import pymupdf
import pytest
from fastapi.testclient import TestClient
from helpers import write_pdf
from test_graph import GOOD, SHEET, SPEC, clause_of, script

from submittal_review.api.app import clean_name, create_app
from submittal_review.llm import ModelError


@pytest.fixture
def serve(db_settings, tmp_path, database_url):
    """Start the app with a scripted model. Can be called again to act out a restart."""
    from submittal_review.db import SCHEMA

    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute(SCHEMA.read_text())
        db.execute("TRUNCATE projects CASCADE")
    opened = []

    def start(fake=None, **changes) -> TestClient:
        given = db_settings.model_copy(update={"embeddings": False, "web_dir": tmp_path / "web"} | changes)
        client = TestClient(create_app(given, provider=fake or script()), raise_server_exceptions=False)
        opened.append(client)
        return client.__enter__()

    yield start
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def files(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    return write_pdf(folder / "spec.pdf", [SPEC]).read_bytes(), write_pdf(folder / "sheet.pdf", [SHEET]).read_bytes()


def new_project(client, files, name="Library") -> str:
    answer = client.post("/api/projects", data={"name": name}, files={"spec": ("manual.pdf", files[0])})
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def new_review(client, project, files, name="sheet.pdf", section="08 51 13") -> str:
    data = {"section": section} if section else {}
    answer = client.post(f"/api/projects/{project}/reviews", data=data, files={"submittal": (name, files[1])})
    assert answer.status_code == 201, answer.text
    return answer.json()["id"]


def wait(client, review, *wanted) -> dict:
    for _ in range(400):
        found = client.get(f"/api/reviews/{review}").json()
        if found["status"] in wanted:
            return found
        time.sleep(0.02)
    raise AssertionError(f"still {found['status']}, wanted {wanted}: {found['error']}")


def test_from_upload_to_letter(serve, files):
    client = serve()
    project = new_project(client, files)
    assert client.get(f"/api/projects/{project}/sections").json() == [
        {"number": "08 51 13", "title": "ALUMINUM WINDOWS", "page": 1}
    ]
    review = new_review(client, project, files)
    found = wait(client, review, "waiting")
    assert found["draft"]["outcome"] == "approved" and found["verdict"] is None and len(found["findings"]) == 5
    assert found["product"]["product"] == "Series 40" and found["files"]["submittal"]["name"] == "sheet.pdf"
    assert client.get(f"/api/reviews/{review}/letter").status_code == 409  # still a draft

    places = client.get(f"/api/reviews/{review}/highlights/2.02.B").json()
    assert {p["doc"] for p in places} == {"spec", "submittal"} and all(p["boxes"] for p in places)

    verdict = {"outcome": "revise_and_resubmit", "reviewer": "R. Lee", "actions": [
        {"requirement_id": "2.02.B", "action": "edit", "status": "NOT_MET", "reason": "Tested at another size."},
    ]}  # fmt: skip
    assert client.post(f"/api/reviews/{review}/decision", json=verdict).json() == {"status": "decided"}
    letter = client.get(f"/api/reviews/{review}/letter").json()["markdown"]
    assert "Tested at another size." in letter and "R. Lee" in letter and "Revise and resubmit" in letter

    client.put(f"/api/reviews/{review}/letter", json={"markdown": "# My words"})
    pdf = pymupdf.open(stream=client.get(f"/api/reviews/{review}/letter.pdf").content, filetype="pdf")
    assert "My words" in pdf[0].get_text()
    done = client.get(f"/api/reviews/{review}").json()
    assert done["verdict"]["reviewer"] == "R. Lee" and done["verdict"]["decided_at"]
    assert client.get("/api/projects").json()[0]["reviews"][0]["outcome"] == "revise_and_resubmit"


def test_a_decision_is_taken_once_and_only_when_the_review_waits_for_it(serve, files):
    client = serve()
    review = new_review(client, new_project(client, files), files)
    wait(client, review, "waiting")
    url, verdict = f"/api/reviews/{review}/decision", {"outcome": "approved", "reviewer": "R. Lee", "actions": []}
    assert "Say who is reviewing" in client.post(url, json=verdict | {"reviewer": " "}).json()["detail"]
    no_reason = {"requirement_id": "2.02.B", "action": "dismiss"}
    assert "Give a reason" in client.post(url, json=verdict | {"actions": [no_reason]}).json()["detail"]
    answers = []
    both = [threading.Thread(target=lambda: answers.append(client.post(url, json=verdict).status_code)) for _ in "ab"]
    [t.start() for t in both], [t.join() for t in both]
    assert sorted(answers) == [200, 409]
    assert client.post(url, json=verdict).status_code == 409


def test_events_arrive_in_order_and_can_be_picked_up_again(serve, files):
    client = serve()
    review = new_review(client, new_project(client, files), files)
    with client.stream("GET", f"/api/reviews/{review}/events") as answer:
        text = "".join(answer.iter_text())
    events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: {\"")]  # fmt: skip
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1)) and text.endswith("event: end\ndata: {}\n\n")
    assert events[-1]["step"] == "decide" and events[-1]["cost"] > 0
    again = client.get(f"/api/reviews/{review}/events?after={len(events) - 1}").text
    assert again.count("data: {\"") == 1  # fmt: skip


def slow_script(gate: threading.Event):
    """Holds the last check until the gate opens."""

    class Slow(type(script())):
        async def complete(self, model, effort, request):
            import asyncio

            if request.role == "check" and clause_of(request) == "2.02.C":
                while not gate.is_set():
                    await asyncio.sleep(0.01)
            return await super().complete(model, effort, request)

    return Slow(**script().steps)


def checked(client, review) -> set[str]:
    events = client.get(f"/api/reviews/{review}").json()["events"]
    return {e["id"] for e in events if e["step"] == "check" and e["state"] == "done"}


def test_a_stopped_review_goes_on_where_it_was(serve, files):
    gate = threading.Event()
    fake = slow_script(gate)
    client = serve(fake)
    review = new_review(client, new_project(client, files), files)
    for _ in range(300):
        if len(checked(client, review)) == 4:
            break
        time.sleep(0.02)
    assert (
        client.post(f"/api/reviews/{review}/decision", json={"outcome": "approved", "reviewer": "x"}).status_code == 409
    )
    assert client.post(f"/api/reviews/{review}/stop").json() == {"status": "stopped"}
    assert client.post(f"/api/reviews/{review}/stop").status_code == 409
    before = fake.count("requirements"), fake.count("claims")
    gate.set()
    assert client.post(f"/api/reviews/{review}/resume").json() == {"status": "running"}
    assert wait(client, review, "waiting")["draft"]["outcome"] == "approved"
    assert (fake.count("requirements"), fake.count("claims")) == before
    asked = [clause_of(r) for r in fake.asked if r.role == "check"]
    assert asked.count("2.02.A") == 1


def test_a_review_cut_off_by_a_crash_can_be_continued_after_a_restart(serve, files, database_url):
    first = serve(slow_script(threading.Event()))
    review = new_review(first, new_project(first, files), files)
    for _ in range(300):
        if len(checked(first, review)) == 4:
            break
        time.sleep(0.02)
    first.__exit__(None, None, None)
    with psycopg.connect(database_url, autocommit=True) as db:  # a crash leaves the row as it was
        db.execute("UPDATE reviews SET status = 'running' WHERE id = %s", (review,))
    fake = script()
    second = serve(fake)
    assert second.get(f"/api/reviews/{review}").json()["status"] == "stopped"
    second.post(f"/api/reviews/{review}/resume")
    assert wait(second, review, "waiting")["draft"]["outcome"] == "approved"
    assert fake.count("requirements") == 0


def test_an_outage_is_told_plainly_and_can_be_tried_again(serve, files):
    down = {"now": True}

    def flaky(request):
        if down["now"]:
            raise ModelError("provider", "the model service is overloaded")
        return GOOD["2.02.B"]

    client = serve(script({"2.02.B": flaky}))
    review = new_review(client, new_project(client, files), files)
    assert "overloaded" in wait(client, review, "failed")["error"]
    down["now"] = False
    client.post(f"/api/reviews/{review}/resume")
    assert wait(client, review, "waiting")["error"] == ""


def test_a_section_that_is_not_in_the_book_fails_with_a_plain_message(serve, files):
    client = serve()
    review = new_review(client, new_project(client, files), files, section="09 99 99")
    assert wait(client, review, "failed")["error"] == "The spec has no section 09 99 99."


def test_a_bug_never_shows_its_insides(serve, files):
    def broken(request):
        raise RuntimeError("secret path /etc/passwd")

    client = serve(script(claims=broken))
    review = new_review(client, new_project(client, files), files)
    found = wait(client, review, "failed")
    assert "secret" not in json.dumps(found) and "went wrong" in found["error"]


def test_bad_uploads_are_refused_and_leave_nothing_behind(serve, files, tmp_path):
    client = serve(max_upload_mb=0.01)
    big = b"%PDF-1.7" + b"0" * 20_000
    for content, code, says in (
        (b"hello", 422, "not a PDF"),
        (big, 413, "larger than"),
        (b"%PDF-1.7 broken", 422, "damaged"),
    ):
        answer = client.post("/api/projects", data={"name": "x"}, files={"spec": ("a.pdf", content)})
        assert answer.status_code == code and says in answer.json()["detail"]
    assert client.get("/api/projects").json() == []
    assert not list((tmp_path / "data").glob("*.upload")) and not list((tmp_path / "data" / "files").iterdir())


@pytest.mark.parametrize(
    ("given", "shown"),
    [("../../etc/passwd", "passwd"), ("C:\\temp\\sheet.pdf", "sheet.pdf"), ("a\x00b\n.pdf", "ab.pdf"), ("", "document.pdf"), (None, "document.pdf")],
)  # fmt: skip
def test_a_file_name_is_only_ever_shown(given, shown):
    assert clean_name(given) == shown


def left_over(database_url, review) -> list[str]:
    """The tables that still know this review."""
    with psycopg.connect(database_url) as db:
        tables = {"reviews": "id", "events": "review_id", "corrections": "review_id", "checkpoints": "thread_id",
                  "checkpoint_blobs": "thread_id", "checkpoint_writes": "thread_id"}  # fmt: skip
        return [
            t for t, c in tables.items() if db.execute(f"SELECT 1 FROM {t} WHERE {c}::text = %s", [review]).fetchone()
        ]


def test_deleting_a_project_leaves_nothing_of_it_behind(serve, files, tmp_path, database_url):
    client, stored = serve(), tmp_path / "data" / "files"
    gone, stays = new_project(client, files, "Old"), new_project(client, files, "Same spec")
    review = new_review(client, gone, files)
    wait(client, review, "waiting")
    dismissed = {"requirement_id": "2.02.B", "action": "dismiss", "reason": "Not needed."}
    verdict = {"outcome": "rejected", "reviewer": "R. Lee", "actions": [dismissed]}
    assert client.post(f"/api/reviews/{review}/decision", json=verdict).status_code == 200
    assert len(left_over(database_url, review)) == 6 and len(list(stored.iterdir())) == 2
    assert (tmp_path / "data" / "calls" / f"{review}.jsonl").exists()

    assert client.delete(f"/api/projects/{gone}").json() == {"status": "deleted"}
    assert client.get(f"/api/projects/{gone}").status_code == client.get(f"/api/reviews/{review}").status_code == 404
    assert left_over(database_url, review) == [] and not (tmp_path / "data" / "calls" / f"{review}.jsonl").exists()
    assert [p["id"] for p in client.get("/api/projects").json()] == [stays]
    assert len(list(stored.iterdir())) == 1  # the spec, because the other project has the same one
    wait(client, new_review(client, stays, files), "waiting")

    assert client.delete(f"/api/projects/{stays}").status_code == 200 and not list(stored.iterdir())
    assert client.delete(f"/api/projects/{stays}").status_code == 404


def test_deleting_stops_a_review_that_is_still_running(serve, files, tmp_path, database_url):
    client = serve(slow_script(threading.Event()))
    project = new_project(client, files)
    review = new_review(client, project, files)
    for _ in range(300):
        if len(checked(client, review)) == 4:
            break
        time.sleep(0.02)
    assert client.delete(f"/api/projects/{project}").status_code == 200
    time.sleep(0.1)  # long enough for a check that was not stopped to write something
    assert left_over(database_url, review) == [] and not list((tmp_path / "data" / "files").iterdir())


def test_a_bad_drawing_set_does_not_leave_the_spec_behind(serve, files, tmp_path):
    client = serve()
    sent = {"spec": ("a.pdf", files[0]), "drawings": ("b.pdf", b"hello")}
    assert client.post("/api/projects", data={"name": "x"}, files=sent).status_code == 422
    assert client.get("/api/projects").json() == [] and not list((tmp_path / "data" / "files").iterdir())


def test_unknown_things_are_a_plain_404(serve, files, tmp_path):
    client = serve()
    for path in (
        "projects/x",
        "reviews/x",
        "reviews/x/events",
        "nothing",
        "projects/00000000-0000-0000-0000-000000000000",
    ):
        assert client.get(f"/api/{path}").status_code == 404
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("<p>screens</p>")
    (tmp_path / "secret.txt").write_text("no")
    assert "screens" in client.get("/reviews/abc").text
    assert "no" not in client.get("/..%2Fsecret.txt").text
    assert client.get("/a%00b").status_code == 404


def test_searching_a_document_of_the_review(serve, files):
    client = serve()
    review = new_review(client, new_project(client, files), files)
    for _ in range(300):
        hits = client.get(f"/api/reviews/{review}/search", params={"doc": "submittal", "q": "design pressure"}).json()
        if hits:
            break
        time.sleep(0.02)
    assert hits[0]["page"] == 1 and "55 psf" in hits[0]["snippet"]
    assert client.get(f"/api/reviews/{review}/search", params={"doc": "drawings", "q": "x"}).status_code == 404


def test_scorecards_are_listed(serve, tmp_path):
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "a.json").write_text('{"name": "a"}')
    assert serve(results_dir=tmp_path / "results").get("/api/evals").json() == [{"name": "a"}]


def test_an_upload_that_is_far_too_large_is_refused_before_it_is_taken_in(serve):
    client = serve(max_upload_mb=0.01)
    form = {"Content-Type": "multipart/form-data; boundary=x"}
    huge = client.post("/api/projects", content=b"--x", headers=form | {"Content-Length": "999999999"})
    assert huge.status_code == 413 and "larger than" in huge.json()["detail"]

    def pieces():
        yield b"--x"

    unknown = client.post("/api/projects", content=pieces(), headers=form)  # sent in chunks, with no length given
    assert unknown.status_code == 411


def test_a_review_that_cannot_even_start_does_not_stay_running(serve, files, monkeypatch):
    client = serve()
    project = new_project(client, files)

    from submittal_review.llm import Models

    first = iter([RuntimeError("no")])

    def broken_once(*args, **more):
        if error := next(first, None):
            raise error
        return Models(*args, **more)

    monkeypatch.setattr("submittal_review.api.runs.Models", broken_once)
    review = new_review(client, project, files)
    assert "went wrong" in wait(client, review, "failed")["error"]
