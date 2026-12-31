"""One method per step of a review.

Models read and judge. Code owns clause numbers, quotes, arithmetic and the outcome.
"""

import asyncio
import re
from typing import Any

from langgraph.config import get_stream_writer
from langgraph.types import Send, interrupt

from submittal_review.decision import decide
from submittal_review.drawings import pick_regions, terms
from submittal_review.graph import evidence
from submittal_review.graph.answers import (
    Checked,
    Critique,
    DrawingFacts,
    Label,
    Labels,
    Product,
    Scope,
    SectionChoice,
    Transcript,
)
from submittal_review.graph.state import Review
from submittal_review.llm import Image, ModelError, Models, Request
from submittal_review.models import CHECKED_KINDS, Citation, Finding, Kind, Requirement, Status, Verdict
from submittal_review.prompts import prompt
from submittal_review.quantities import compare
from submittal_review.quotes import MINUS, find_quote, plain
from submittal_review.spec_book import Clause, Section, SpecBook, normal_number

MOST_RETRIES = 2
CLAUSES_PER_CALL = 40
MOST_SCANNED_PAGES = 20
PICTURES = 3  # first pages shown as pictures, because a marked model is often only a drawn box or a tick
MAKER_NAME = 15  # words. Longer than this is a condition of its own
PAPERWORK = re.compile(r"([\w/]+ ){0,3}submittals?\b(?! review)", re.I)  # articles that only list what to send in
MAKERS = re.compile(r"manufactur|basis.of.design|products? by|compan(y|ies)", re.I)
NO_ANSWER = {"refusal", "cut_off", "schema"}  # this one question failed. Anything else is an outage and stops the run

WHY_NOT_CHECKED = {
    Kind.OTHER_SUBMITTAL: "Proven by a different document, not by product data.",
    Kind.EXECUTION: "Site work, not a property of the product.",
    Kind.ADMINISTRATIVE: "Not a product requirement.",
}


class Steps:
    """The steps of one review. Holds opened files, never results: those live in the saved state."""

    def __init__(self, models: Models):
        self._models = models
        self._files: dict[tuple, evidence.Files] = {}
        self._books: dict[str, SpecBook] = {}
        self._texts: dict[str, dict[int, str]] = {}

    def files(self, state: Review) -> evidence.Files:
        paths = {k: state.get(f"{k}_path") for k in ("spec", "submittal", "drawings")}
        return self._files.setdefault(tuple(paths.values()), evidence.Files(paths))

    def book(self, state: Review) -> SpecBook:
        path = state["spec_path"]
        if path not in self._books:
            self._books[path] = SpecBook(self.files(state)["spec"], state.get("spec_transcripts"))
        return self._books[path]

    def pages(self, state: Review) -> dict[int, str]:
        path = state["submittal_path"]
        if path not in self._texts:
            self._texts[path] = evidence.submittal_pages(self.files(state)["submittal"], state.get("transcripts") or {})
        return self._texts[path]

    # Reading

    async def intake(self, state: Review) -> dict:
        tell(step="intake", state="start")
        submittal = self.files(state)["submittal"]
        transcripts = await self._read_scans(submittal)
        self._texts.pop(state["submittal_path"], None)
        known = {**state, "transcripts": transcripts}
        book = self.book(state)
        if not book.sections:
            raise CannotReview("No spec sections could be read in the project manual. Is it a scan without text?")
        number = state.get("section") or await self._choose_section(book, self.pages(known))
        section = book.find(number)
        if section is None:
            raise CannotReview(self._no_section(state, normal_number(number) or number))
        spec_transcripts = await self._read_spec_scans(state, section)
        if spec_transcripts:  # a page read by eye can hold the end of the section, or its next article
            self._books.pop(state["spec_path"])
            section = self.book({**state, "spec_transcripts": spec_transcripts}).find(number) or section
        info = {"number": section.number, "title": section.title, "start": section.start, "end": section.end}
        name = f"{section.number} {section.title}"
        by_eye = f". {len(spec_transcripts)} of its pages are pictures and were read by eye" if spec_transcripts else ""
        tell(step="intake", state="done", note=f"Section {name}, page {section.start}{by_eye}", section=name)
        unread = [
            n for n in range(1, submittal.page_count + 1) if submittal.is_scanned(n) and str(n) not in transcripts
        ]
        pages = f"{len(unread)} scanned pages from page {unread[0]} on" if unread else ""
        why = f"Only the first {MOST_SCANNED_PAGES} scanned pages of a submittal are read."
        left_out = {"scans": {"clause": "Submittal", "name": pages, "why": why}} if unread else {}
        return {
            "section_info": info, "transcripts": transcripts, "spec_transcripts": spec_transcripts,
            "not_checked": left_out,
        }  # fmt: skip

    def _no_section(self, state: Review, number: str) -> str:
        spec = self.files(state)["spec"]
        pictures = sum(spec.is_scanned(n) for n in range(1, spec.page_count + 1))
        hint = f" {pictures} of its pages are pictures without text, so it may be there." if pictures else ""
        return f"The spec has no section {number}.{hint}"

    async def _read_spec_scans(self, state: Review, section: Section) -> dict[str, str]:
        """A clause on a page nobody can read would silently never be checked, so those pages are read by eye."""
        spec = self.files(state)["spec"]
        scanned = [n for n in range(section.start, section.end + 1) if spec.is_scanned(n)]
        if len(scanned) > MOST_SCANNED_PAGES:
            raise CannotReview(
                f"Section {section.number} has {len(scanned)} scanned pages, and at most {MOST_SCANNED_PAGES} can be "
                "read. Upload a spec with text in it."
            )
        return await self._read_pages(spec, scanned)

    async def _read_scans(self, doc) -> dict[str, str]:
        scanned = [n for n in range(1, doc.page_count + 1) if doc.is_scanned(n)][:MOST_SCANNED_PAGES]
        return await self._read_pages(doc, scanned)

    async def _read_pages(self, doc, scanned: list[int]) -> dict[str, str]:
        async def read(n: int) -> str:
            image = Image(doc.png(n, dpi=130), f"{doc.sha256}:{n}:130")
            reply = await self._models.ask(
                Request("read", prompt("transcribe"), "Copy the text of this page.", Transcript, images=(image,))
            )
            return reply.value.text

        texts = await asyncio.gather(*map(read, scanned))
        return {str(n): text for n, text in zip(scanned, texts, strict=True)}

    async def _choose_section(self, book: SpecBook, pages: dict[int, str]) -> str:
        listing = "\n".join(f"{s.number} {s.title}" for s in book.sections)
        start = "\n".join(pages.values())[:6000]
        ask = f"Spec sections:\n{listing}\n\nFirst pages of the submittal:\n{start}"
        reply = await self._models.ask(Request("section", prompt("section"), ask, SectionChoice))
        if not reply.value.number.strip():
            raise CannotReview("No section of this spec covers the submitted product. Give the section number.")
        return reply.value.number

    async def requirements(self, state: Review) -> dict:
        tell(step="requirements", state="start")
        book = self.book(state)
        clauses = book.clauses(book.find(state["section_info"]["number"]))
        readable = [c for c in clauses if c.part < 3]
        if not readable:
            raise CannotReview("This section has no numbered clauses that can be read.")
        labels = await self._label(readable)
        listed, not_checked = sort_clauses(readable, labels)
        if not listed:
            raise CannotReview("This section has no product requirements to check a data sheet against.")
        if len(readable) < len(clauses):
            not_checked["part-3"] = {"clause": "Part 3", "name": "Execution", "why": WHY_NOT_CHECKED[Kind.EXECUTION]}
        tell(step="requirements", state="done", note=f"{len(listed)} product requirements in {len(clauses)} clauses")
        return {"listed": [r.model_dump(mode="json") for r in listed], "not_checked": not_checked}

    async def _label(self, clauses: list[Clause]) -> dict[str, Label]:
        """Every clause gets a label. One the model skips twice is kept as a requirement, so nothing drops out."""

        async def ask(batch: list[Clause]) -> dict[str, Label]:
            lines = "\n".join(f"{c.id} | {c.context[-200:]} | {c.text}" for c in batch)
            reply = await self._models.ask(Request("requirements", prompt("requirements"), lines, Labels))
            given = {c.id for c in batch}
            return {a.id: a for a in reversed(reply.value.clauses) if a.id in given}

        labels: dict[str, Label] = {}
        for _ in range(2):
            missing = [c for c in clauses if c.id not in labels]
            batches = [missing[i : i + CLAUSES_PER_CALL] for i in range(0, len(missing), CLAUSES_PER_CALL)]
            for part in await asyncio.gather(*map(ask, batches)):
                labels |= part
        return labels

    async def claims(self, state: Review) -> dict:
        tell(step="claims", state="start")
        doc = self.files(state)["submittal"]
        images = tuple(
            Image(doc.png(n, dpi=90), f"{doc.sha256}:{n}:90") for n in range(1, min(doc.page_count, PICTURES) + 1)
        )
        text = evidence.as_text(self.pages(state))[:60_000]
        called = f"The sender calls it: {name}\n" if (name := state.get("stated_product")) else ""
        ask = f"{called}The submittal has {doc.page_count} pages. The first ones are also shown as pictures.\n\n{text}"
        reply = await self._models.ask(Request("claims", prompt("claims"), ask, Product, images=images))
        product = reply.value
        name = f"{product.manufacturer} {product.product}".strip()
        tell(step="claims", state="done", note=f"{name} ({product.document_name})", product=name)
        return {"product": product.model_dump(mode="json")}

    async def drawings(self, state: Review) -> dict:
        """What the drawing set says about this product. A fact whose quote is not on the sheet is thrown away."""
        if not state.get("drawings_path") or not (state.get("options") or {}).get("drawings"):
            return {"drawing_facts": []}
        tell(step="drawings", state="start")
        doc = self.files(state)["drawings"]
        product_type = state["product"]["product_type"]
        regions = pick_regions(doc, terms(product_type, state["section_info"]["title"]))
        facts: list[dict] = []
        if regions:
            images = tuple(Image(doc.png(r.page, 130, r.clip), f"{doc.sha256}:{r.page}:{r.clip}") for r in regions)
            pictures = "\n".join(f"Picture {i}: page {r.page}" for i, r in enumerate(regions, 1))
            ask = f"The product: {describe(state['product'])}\nSpec section: {title(state)}\n{pictures}"
            reply = await self._models.ask(Request("drawings", prompt("drawings"), ask, DrawingFacts, images=images))
            facts = [f.model_dump() for f in reply.value.facts if find_quote(doc, f.page, f.quote)]
        tell(step="drawings", state="done", note=f"{len(facts)} facts from {len(regions)} places in the drawings")
        return {"drawing_facts": facts}

    async def scope(self, state: Review) -> dict:
        tell(step="scope", state="start")
        listed = [Requirement(**r) for r in state["listed"]]
        lines = "\n".join(f"{r.id} | {r.context[-200:]} | {r.name}: {r.text[:300]}" for r in listed)
        ask = f"Submitted: {describe(state['product'])}\n\nRequirements of section {title(state)}:\n{lines}"
        reply = await self._models.ask(Request("scope", prompt("scope"), ask, Scope))
        others = {o.id: o.about for o in reply.value.not_this_product}
        kept = [r for r in listed if r.id not in others] or listed
        left_out = {r.id: {"clause": r.clause, "name": r.name, "why": f"About a different item: {others[r.id]}."}
                    for r in listed if r not in kept}  # fmt: skip
        tell(step="scope", state="done", note=f"{len(kept)} apply to this product",
             requirements=[{"id": r.id, "clause": r.clause, "name": r.name} for r in kept])  # fmt: skip
        return {"requirements": [r.model_dump(mode="json") for r in kept], "not_checked": left_out}

    # Checking

    def send_checks(self, state: Review) -> list[Send]:
        """One checker per requirement: all of them the first time, then only the ones that must look again."""
        again = state.get("retry") or {}
        chosen = [r for r in state["requirements"] if r["id"] in again] if again else state["requirements"]
        return [Send("check", self._task(state, r, feedback=again.get(r["id"], ""))) for r in chosen]

    @staticmethod
    def _task(state: Review, requirement: dict, **more: Any) -> dict:
        """What one checker or critic needs to know."""
        task = {k: state.get(k) for k in ("spec_path", "submittal_path", "drawings_path", "section_info", "product")}
        task |= {k: state.get(k) for k in ("transcripts", "spec_transcripts", "drawing_facts")}

        # Whether other makers are allowed decides how a different design is judged, so everyone gets to see it.
        def makers(rows: list[dict]) -> list[str]:
            return [f"{r['clause']}: {r['text']}" for r in rows if r["kind"] == Kind.MANUFACTURER]

        task["makers"] = makers(state["requirements"])
        if not task["makers"] and (others := makers(state["listed"])):
            task["makers"] = ["No maker is named for this product. These were judged to be about other items:", *others]
        previous = (state.get("findings") or {}).get(requirement["id"])
        return task | {"requirement": requirement, "previous": previous} | more

    async def check(self, task: dict) -> dict:
        need = Requirement(**task["requirement"])
        previous = task.get("previous") or {}
        attempt = previous.get("attempts", 0) + 1
        tell(step="check", state="start", id=need.id, attempt=attempt)
        parts = context(task, need)
        if facts := task.get("drawing_facts"):
            lines = "\n".join(f"- page {f['page']}: {f['fact']}" for f in facts)
            parts.append(f"What the drawings say about this product:\n{lines}")
        if task["feedback"]:
            parts.append(
                f"An earlier answer was {previous['status']}, because: {previous['reason']}\n"
                f"It was sent back: {task['feedback']}\nLook again and give your own answer."
            )
        try:
            reply = await self._models.ask(
                Request("check", prompt("check"), "\n\n".join(parts), Checked, shared=self._shared(task, need))
            )
            finding, problem = self._judge(task, need, reply.value, attempt)
            finding.checked_by = reply.model
        except ModelError as error:
            if error.kind not in NO_ANSWER:
                raise
            finding, problem = blank(need, attempt, "The checker gave no usable answer for this requirement."), ""
        tell(step="check", state="done", id=need.id, attempt=attempt, status=finding.status, reason=finding.reason)
        settled = {need.id: True} if finding.flagged else {}
        return {
            "findings": {need.id: finding.model_dump(mode="json")}, "problems": {need.id: problem}, "settled": settled,
        }  # fmt: skip

    def _shared(self, task: dict, need: Requirement) -> str:
        text = evidence.as_text(self.pages(task), f"{need.context} {need.name} {need.text}")
        return f"The submittal, page by page:\n\n{text}"

    def _judge(self, task: dict, need: Requirement, answer: Checked, attempt: int) -> tuple[Finding, str]:
        """The answer as a finding, and what code can already prove wrong with it."""
        files, problem = self.files(task), ""
        citations: list[Citation] = []
        if answer.quote.strip():
            page = evidence.locate(files["submittal"], answer.page or 1, answer.quote, task.get("transcripts") or {})
            if page:
                citations.append(Citation(doc="submittal", page=page, quote=answer.quote))
            elif answer.status is not Status.CANNOT_VERIFY:
                problem = f'The quote "{answer.quote}" is not in the submittal. Copy the words exactly as printed.'
        elif answer.status is not Status.CANNOT_VERIFY:
            problem = f"{answer.status} needs a quote from the submittal that proves it."
        if spec := evidence.cite_spec(files["spec"], need.page, need.text, task.get("spec_transcripts") or {}):
            citations.append(spec)
        by_numbers = self._numbers(need, answer)
        if by_numbers is not None and answer.status is not Status.CANNOT_VERIFY:
            if by_numbers is not (answer.status is not Status.NOT_MET):
                c = answer.comparison
                verb = "satisfies" if by_numbers else "does not satisfy"
                problem = problem or (
                    f"By arithmetic, {c.submitted} {verb} {c.rule} {c.required}, which contradicts {answer.status}."
                )
        finding = Finding(
            requirement_id=need.id, clause=need.clause, name=need.name, kind=need.kind, status=answer.status,
            reason=answer.reason, citations=citations, attempts=attempt,
            by_numbers=by_numbers is not None and not problem,
            critical=answer.status is Status.CANNOT_VERIFY and need.measurable and answer.worth_sending_back,
        )  # fmt: skip
        return finding, problem

    @staticmethod
    def _numbers(need: Requirement, answer: Checked) -> bool | None:
        """Compare only values that are really in the clause and in the quote, never ones the model made up."""
        c = answer.comparison
        if c is None or not (digits(c.required) and digits(c.submitted)):
            return None
        if not digits(c.required) <= digits(f"{need.context} {need.text}"):
            return None
        if not digits(c.submitted) <= digits(answer.quote):
            return None
        return compare(c.required, c.rule, c.submitted)

    async def collect(self, state: Review) -> dict:
        """Every checker has reported. Nothing to do but wait for them."""
        return {"retry": {}}

    def send_critiques(self, state: Review) -> list[Send] | str:
        if (state.get("options") or {}).get("critic") is False:
            return "settle"
        needs = {r["id"]: r for r in state["requirements"]}
        sends = []
        for id, record in state["findings"].items():
            finding, need = Finding(**record), Requirement(**needs[id])
            if state["settled"].get(id) or state["problems"].get(id) or not worth_a_second_look(finding, need):
                continue
            sends.append(Send("critique", self._task(state, needs[id])))
        return sends or "settle"

    async def critique(self, task: dict) -> dict:
        need, finding = Requirement(**task["requirement"]), Finding(**task["previous"])
        tell(step="critique", state="start", id=need.id)
        quoted = "\n".join(f'- page {c.page}: "{c.quote}"' for c in finding.citations if c.doc == "submittal")
        said = f"The reviewer said: {finding.status}\nReason: {finding.reason}\nQuotes:\n{quoted or '- none'}"
        ask = "\n\n".join([*context(task, need), said])
        try:
            reply = await self._models.ask(
                Request("critique", prompt("critique"), ask, Critique, shared=self._shared(task, need))
            )
            verdict = reply.value.model_dump()
        except ModelError as error:
            if error.kind not in NO_ANSWER:
                raise
            verdict = {"verdict": "unread", "reason": "The second reader gave no usable answer."}
        tell(step="critique", state="done", id=need.id, verdict=verdict["verdict"], reason=verdict["reason"])
        return {"verdicts": {need.id: verdict | {"attempt": finding.attempts}}}

    async def settle(self, state: Review) -> dict:
        """Keep a finding, send it back, or stop claiming anything. Never more than two retries."""
        findings, settled, retry = {}, {}, {}
        needs = {r["id"]: Requirement(**r) for r in state["requirements"]}
        for id, record in state["findings"].items():
            if state["settled"].get(id):
                continue
            finding = Finding(**record)
            verdict = (state.get("verdicts") or {}).get(id) or {}
            if verdict.get("attempt") != finding.attempts:
                verdict = {}  # about an earlier answer
            complaint = state["problems"].get(id) or (verdict["reason"] if verdict.get("verdict") == "retry" else "")
            if complaint and finding.attempts <= MOST_RETRIES:
                retry[id] = complaint
                continue
            settled[id] = True
            if complaint:
                findings[id] = give_up(finding, f"No answer held up after {finding.attempts} tries. {complaint}")
            elif verdict.get("verdict") == "downgrade":
                was_a_claim = finding.status is not Status.CANNOT_VERIFY
                lowered = finding.model_copy(update={"status": Status.CANNOT_VERIFY, "reason": verdict["reason"]})
                # A failure that turned out unproven must still hold up approval.
                lowered.critical = finding.status is Status.NOT_MET or (
                    needs[id].measurable and verdict["worth_sending_back"]
                )
                if was_a_claim:
                    lowered.flagged = f"First marked {finding.status}: {finding.reason}"
                findings[id] = lowered
            elif verdict.get("verdict") == "unread":  # a pass that nobody could confirm is not a pass
                passed = finding.status in (Status.MET, Status.MET_WITH_NOTE)
                was = f"{verdict['reason']} First marked {finding.status}."
                flag = give_up(finding, was) if passed else finding.model_copy(update={"flagged": verdict["reason"]})
                findings[id] = flag
        for id, reason in retry.items():
            tell(step="settle", state="retry", id=id, reason=reason)
        return {
            "findings": {i: f.model_dump(mode="json") for i, f in findings.items()}, "settled": settled, "retry": retry,
        }  # fmt: skip

    def after_settling(self, state: Review) -> list[Send] | str:
        return self.send_checks(state) if state.get("retry") else "decide"

    # Deciding

    async def decide(self, state: Review) -> dict:
        findings = [Finding(**f) for f in state["findings"].values()]
        named = bool(state.get("named_product"))
        decision = decide(findings, wrong_document=wrong_document(state["product"]), named_product=named)
        tell(step="decide", state="done", outcome=decision.outcome, rule=decision.rule, because=decision.because)
        return {"decision": decision.model_dump(mode="json")}

    async def human(self, state: Review) -> dict:
        """The review stops here until a person decides, today or next week."""
        answer = interrupt({"decision": state["decision"], "findings": list(state["findings"].values())})
        return {"human": Verdict.model_validate(answer).model_dump(mode="json")}


class CannotReview(ValueError):
    """These files or this section cannot be reviewed. The message is safe to show to a person."""


def tell(**event: Any) -> None:
    """Progress for whoever is watching."""
    get_stream_writer()(event)


def sort_clauses(clauses: list[Clause], labels: dict[str, Label]) -> tuple[list[Requirement], dict[str, dict]]:
    """Requirements to check, and the rest with the reason. A list item joins the clause it belongs to."""
    kinds = _kinds(clauses, labels)
    listed: dict[str, Requirement] = {}
    left_out: dict[str, dict] = {}
    latest: dict[str, str] = {}  # clause number to id of the requirement that now holds its text
    for c in clauses:
        label, kind = labels.get(c.id), kinds[c.id]
        parent = latest.get(_above(c.clause))
        latest[c.clause] = c.id
        if kind == "part_of_parent" and parent in listed:
            listed[parent].text += f"\n{c.clause.rpartition('.')[2]}. {c.text}"
            listed[parent].measurable |= label.measurable
            latest[c.clause] = parent
            continue
        if kind == "part_of_parent":  # nothing above it was kept, so it has to stand by itself
            kind = "manufacturer" if MAKERS.search(c.context) else "material"
        if kind == "heading":
            continue
        name = label.name if label else " ".join(c.text.split()[:5])
        if Kind(kind) not in CHECKED_KINDS:
            left_out[c.id] = {"clause": c.clause, "name": name, "why": WHY_NOT_CHECKED[Kind(kind)]}
            continue
        listed[c.id] = Requirement(
            id=c.id, clause=c.clause, text=c.text, context=c.context, name=name, value=label.value if label else "",
            kind=Kind(kind), measurable=label.measurable if label else False, page=c.page,
        )  # fmt: skip
    return list(listed.values()), left_out


def _kinds(clauses: list[Clause], labels: dict[str, Label]) -> dict[str, str]:
    """The model's labels, put right where the shape of the list says otherwise."""
    kinds = {c.id: labels[c.id].kind if c.id in labels else "performance" for c in clauses}
    by_number = {c.clause: c for c in reversed(clauses)}
    for c in clauses:
        if PAPERWORK.match(c.context):
            kinds[c.id] = "other_submittal"
        above = by_number.get(_above(c.clause))
        # Names in a list of makers are one requirement together, not one each.
        is_name = len(c.text.split()) <= MAKER_NAME and not c.text.rstrip().endswith(":")
        if above and kinds[c.id] == "manufacturer" and is_name:
            if kinds[above.id] == "manufacturer" or above.text.rstrip().endswith(":"):
                kinds[c.id] = "part_of_parent"
    for c in clauses:
        below = [k for k in clauses if k.clause.startswith(f"{c.clause}.")]
        joined = any(kinds[k.id] == "part_of_parent" for k in below if _above(k.clause) == c.clause)
        if joined and kinds[c.id] == "heading":
            kinds[c.id] = "manufacturer" if MAKERS.search(f"{c.context} {c.text}") else "material"
        elif below and not joined and c.text.rstrip().endswith(":"):
            kinds[c.id] = "heading"  # it only introduces the clauses below, and those are judged one by one
    return kinds


def _above(clause: str) -> str:
    return clause.rpartition(".")[0]


def describe(product: dict) -> str:
    chosen = "" if product["model_chosen"] else ", no single model marked"
    return (
        f"{product['manufacturer']} {product['product']} ({product['product_type']}{chosen}). "
        f"Document: {product['document_name']}, {product['document_type'].replace('_', ' ')}."
    )


def title(state: dict) -> str:
    return f"{state['section_info']['number']} {state['section_info']['title']}"


def about(need: Requirement) -> str:
    where = f"\nIt sits under: {need.context}" if need.context else ""
    return f"Requirement {need.clause}, {need.name} ({need.kind}){where}\nText: {need.text}"


def context(task: dict, need: Requirement) -> list[str]:
    """What the first and the second reader both get to know, apart from the submittal itself."""
    makers = "\n".join(task["makers"]) or "Nothing. No maker is named, so any maker's product may be submitted."
    return [
        f"Submitted: {describe(task['product'])}", f"Spec section {title(task)}", about(need),
        f"What this section says about makers and substitutions:\n{makers}",
    ]  # fmt: skip


def wrong_document(product: dict) -> str:
    return "" if product["document_type"] == "data_sheet" else product["document_name"]


def worth_a_second_look(finding: Finding, need: Requirement) -> bool:
    if finding.status is Status.CANNOT_VERIFY:
        return finding.critical
    return finding.status is not Status.MET or need.measurable and not finding.by_numbers


def blank(need: Requirement, attempt: int, why: str) -> Finding:
    return Finding(
        requirement_id=need.id, clause=need.clause, name=need.name, kind=need.kind, status=Status.CANNOT_VERIFY,
        critical=True, reason=why, attempts=attempt, flagged=why,
    )  # fmt: skip


def give_up(finding: Finding, why: str) -> Finding:
    changes = {"status": Status.CANNOT_VERIFY, "critical": True, "flagged": why}
    return finding.model_copy(update=changes)


def digits(text: str) -> set[str]:
    """The numbers in a text. A minus belongs to its number, so 40 is not found in -40."""
    return {n.replace(",", "") for n in re.findall(rf"(?:{MINUS})?(?:\d[\d,]*(?:\.\d+)?|\.\d+)", plain(text))}
