"""Check every practice label against its PDFs: hashes, page counts, and that each quote is on the page it names.

uv run submittal fetch practice
uv run python scripts/check_practice.py
"""

import sys
from collections import Counter
from pathlib import Path

import yaml

from submittal_review.config import settings
from submittal_review.documents import Document
from submittal_review.evals import practice
from submittal_review.quotes import find_quote


def main() -> int:
    problems: list[str] = []
    cache = settings().cache_dir / "practice"

    def open_pdf(document: dict, where: str) -> Document | None:
        path = cache / f"{document['sha256']}.pdf"
        if not path.exists():
            problems.append(f"{where}: not downloaded")
            return None
        pdf = Document.open(path)
        if pdf.sha256 != document["sha256"] or pdf.page_count != document["pages"]:
            problems.append(f"{where}: not the file that was labeled")
        return pdf

    outcomes: Counter[str] = Counter()
    for folder in sorted(p.parent for p in Path(practice.FOLDER).glob("*/project.yaml")):
        project = yaml.safe_load((folder / "project.yaml").read_text())
        spec = open_pdf(project["documents"]["spec"], f"{folder.name} spec")
        for path in sorted((folder / "cases").glob("*.yaml")):
            case = yaml.safe_load(path.read_text())
            outcomes[case["expected_outcome"]] += 1
            submittal = open_pdf(case["submittal"], case["id"])
            for f in case["expected_findings"]:
                where = f"{case['id']} {f['clause']}"
                if spec and not find_quote(spec, f["spec_page"], f["spec_quote"]):
                    problems.append(f"{where}: spec quote is not on page {f['spec_page']}")
                quote = f.get("submittal_quote")
                if submittal and quote and not find_quote(submittal, f["submittal_page"], quote):
                    problems.append(f"{where}: submittal quote is not on page {f['submittal_page']}")
    for problem in problems:
        print("PROBLEM", problem)
    print(f"{sum(outcomes.values())} cases {dict(outcomes)}, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
