"""Export synthetic assessments for the offline browser tour. No network or database."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from app.demo import fixture
from app.eligibility.engine import assess
from app.eligibility.evaluation import ON, profile
from app.eligibility.rules import Citation, Rule, RuleSet

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "frontend/src/app/demo/samples.json"
BIDDERS = [
    ("First-time bidder", "GST status unknown · Deposit budget unknown", profile()),
    (
        "Established MSME",
        "GST and current Udyam proof · ₹30,000 budget",
        profile(
            registrations=[
                {"kind": "gst", "status": "available"},
                {"kind": "udyam", "status": "available", "supporting_document": "available"},
            ],
            financials={"emd_budget_inr": 30000},
        ),
    ),
    (
        "Startup with limited experience",
        "GST registered · No Udyam registration · ₹20,000 budget",
        profile(
            registrations=[
                {"kind": "gst", "status": "available"},
                {"kind": "udyam", "status": "not_available"},
            ],
            financials={"emd_budget_inr": 20000},
            experience={"relevant_years": 1},
        ),
    ),
]


def sample(title: str, deposit: int) -> dict[str, object]:
    pages = [
        [f"SYNTHETIC NOTICE: {title.upper()}", fixture.GST_TEXT, fixture.DELIVERY_TEXT],
        [*fixture.NOTICE_PAGES[1]],
        [*fixture.AMENDMENT_PAGES[0]],
    ]
    amounts = {fixture.EMD_TEXT: fixture.EMD_TEXT.replace("50,000", f"{deposit:,}")}
    passages = {line: UUID(int=i) for i, page in enumerate(pages, 1) for line in page}
    pages[1][1] = amounts[fixture.EMD_TEXT]

    def cite(line: str) -> Citation:
        page = passages[line].int
        return Citation(
            title=title,
            url="https://example.test/notice",
            page=page if page != 3 else 1,
            quote=amounts.get(line, line),
        )

    rules = []
    for item in fixture.items(passages, advanced=True):
        assert item.rule
        data = item.rule.model_dump()
        if item.id == "emd":
            data["expression"]["value"] = deposit
        rules.append(
            Rule(
                id=item.id,
                evidence=[cite(ref.passage) for ref in item.sources],
                exemption_evidence=[cite(ref.passage) for ref in item.exemption_sources],
                **data,
            )
        )

    def release(count: int) -> list[dict[str, object]]:
        results = []
        for _, _, bidder in BIDDERS:
            result = assess(
                RuleSet(rules=rules[:count], complete=True),
                bidder,
                ON,
                None,
                require_readiness=True,
            )
            tasks = [task.title for task in result.checklist if task.requirement_id != "emd"]
            if result.findings[1].status == "exempted":
                tasks.append("Current Udyam proof for the EMD exemption")
            else:
                tasks.append(
                    f"Confirm ₹{deposit:,} deposit or verify exemption with current Udyam proof"
                    if result.findings[1].status == "conditional"
                    else f"Arrange ₹{deposit:,} deposit"
                )
            results.append(
                {
                    "overall": result.overall,
                    "findings": [
                        {
                            "title": f.title,
                            "status": f.status,
                            "action": f.next_action,
                            "explanation": f.explanation,
                            "page": item.evidence[0].page,
                        }
                        for f, item in zip(result.findings, rules[:count], strict=True)
                    ],
                    "tasks": tasks,
                }
            )
        return results

    return {"title": title, "pages": pages, "before": release(2), "after": release(3)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = {
        "personas": [{"title": title, "details": details} for title, details, _ in BIDDERS],
        "tenders": [
            sample("Water pump kits", 50000),
            sample("Water pump kits · School lot", 15000),
        ],
    }
    if args.check:
        if json.loads(OUTPUT.read_text()) != output:
            raise SystemExit("Regenerate samples with python -m scripts.export_demo")
    else:
        OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
