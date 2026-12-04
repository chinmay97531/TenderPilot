"""Evaluate Phase 7 against manually annotated synthetic source documents."""

import argparse
import asyncio
import json
import re
from time import perf_counter
from typing import Any
from uuid import UUID

from pydantic_ai.usage import RunUsage

from app.ai.context import Evidence, SourcePage, batches, bound, encode
from app.ai.evaluation import CASES
from app.ai.intelligence import clean, validate
from app.ai.provider import AnalysisError, Provider, provider_for, request_batch
from app.core.config import Settings

ANNOTATION = re.compile(r"^\[[a-z]+/[a-z_]+(?:\|[^\]]+)?\] ", re.M)


def unlabelled_tables(tables: tuple[dict[str, Any], ...]) -> list[dict[str, Any]]:
    return [
        {
            **table,
            "rows": [
                [ANNOTATION.sub("", cell) if cell else cell for cell in row]
                for row in table["rows"]
            ],
        }
        for table in tables
    ]


async def evaluate(settings: Settings, *, live: bool, limit: int) -> dict[str, object]:
    from app.ai.intelligence import consolidate

    provider = provider_for(settings) if live else Provider("mock", "deterministic-fixture-v1")
    if live and (
        provider.name != "openai"
        or settings.ai_max_cost_per_analysis is None
        or settings.ai_input_price_per_million is None
        or settings.ai_output_price_per_million is None
        or not 1 <= limit <= 3
    ):
        raise AnalysisError("live_evaluation_requires_pricing_budget_and_limit")
    aggregate = {
        key: 0
        for key in (
            "expected",
            "matched",
            "valid_citations",
            "invalid_citations",
            "unsupported",
            "numerical_expected",
            "numerical_matches",
            "checklist_claims",
            "checklist_supported",
            "mandatory_expected",
            "mandatory_matches",
            "exemption_expected",
            "exemption_matches",
            "missing_checks",
            "missing_passed",
            "structured_runs",
            "input_tokens",
            "output_tokens",
            "requests",
        )
    }
    start = perf_counter()
    zero = UUID(int=0)
    for index, case in enumerate(CASES[:limit], 1):
        metadata: dict[str, object] = {"synthetic": True, "case": case.name}
        pages = [
            SourcePage(
                zero,
                UUID(int=index),
                UUID(int=index),
                1,
                page,
                ANNOTATION.sub("", text) if live else text,
                (unlabelled_tables(case.tables) if live else list(case.tables))
                if page == len(case.pages)
                else [],
                [],
                "native",
            )
            for page, text in enumerate(case.pages, 1)
        ]
        plans, available, skipped = batches(pages, metadata, settings.ai_batch_tokens)
        if len(plans) != 1:
            raise AnalysisError("evaluation_fixture_exceeds_single_batch")
        blocks: list[Evidence] = plans[0]
        payload = encode(blocks, metadata)
        inputs = bound(payload)
        outputs = min(settings.ai_max_output_tokens, 2500)
        price = provider.price(settings, inputs, outputs)
        if inputs > settings.ai_max_input_tokens or (
            price is not None
            and settings.ai_max_cost_per_analysis is not None
            and price > settings.ai_max_cost_per_analysis
        ):
            raise AnalysisError("evaluation_budget_exhausted")
        usage = RunUsage()
        extracted = await request_batch(
            provider, settings, payload, usage, output_limit=outputs, input_limit=inputs
        )
        findings, invalid = validate(extracted, blocks)
        result = consolidate(findings, metadata, available, available, skipped, invalid, [])
        rows = result.findings
        support = {
            (expected.category, expected.key, clean(expected.quote), expected.value)
            for expected in case.expected
        }
        observed = {(item.category, item.key, clean(item.statement), item.value) for item in rows}
        aggregate["expected"] += len(support)
        aggregate["matched"] += len(support & observed)
        aggregate["unsupported"] += len(observed - support)
        aggregate["valid_citations"] += sum(len(item.citations) for item in rows)
        aggregate["invalid_citations"] += invalid
        aggregate["missing_checks"] += len(case.empty)
        aggregate["missing_passed"] += sum(
            not any(row.category == category for row in rows) for category in case.empty
        )
        numerical = {
            row for row in support if row[3] is not None and any(char.isdigit() for char in row[3])
        }
        mandatory = {row for row in support if " must " in row[2] and " or " not in row[2]}
        actual_mandatory = {
            (item.category, item.key, clean(item.statement), item.value)
            for item in rows
            if item.classification == "mandatory"
        }
        exemptions = {row for row in support if row[0] == "exemptions"}
        aggregate["numerical_expected"] += len(numerical)
        aggregate["numerical_matches"] += len(numerical & observed)
        aggregate["mandatory_expected"] += len(mandatory)
        aggregate["mandatory_matches"] += len(mandatory & actual_mandatory)
        aggregate["checklist_claims"] += sum(row[0] == "documents" for row in observed)
        aggregate["checklist_supported"] += sum(row[0] == "documents" for row in observed & support)
        aggregate["exemption_expected"] += len(exemptions)
        aggregate["exemption_matches"] += sum(
            (row.category, row.key, clean(row.statement), row.value) in exemptions
            and row.exemption == "conditional"
            for row in rows
        )
        aggregate["structured_runs"] += 1
        for key in ("input_tokens", "output_tokens", "requests"):
            aggregate[key] += getattr(usage, key)
    cost = provider.price(settings, aggregate["input_tokens"], aggregate["output_tokens"])
    return {
        "mode": "live_model_on_synthetic_documents" if live else "mock_fixture_conformance",
        "synthetic_documents": min(limit, len(CASES)),
        "real_documents": 0,
        "live_model_requests": aggregate["requests"] if live else 0,
        "latency_seconds": round(perf_counter() - start, 3),
        "estimated_usd": str(cost) if cost is not None else None,
        **aggregate,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-approved", action="store_true")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    limit = args.limit if args.limit is not None else (1 if args.live_approved else len(CASES))
    if not 1 <= limit <= len(CASES):
        parser.error("Invalid evaluation document limit.")
    try:
        print(json.dumps(asyncio.run(evaluate(Settings(), live=args.live_approved, limit=limit))))
    except AnalysisError as exc:
        print(json.dumps({"error": exc.code}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
