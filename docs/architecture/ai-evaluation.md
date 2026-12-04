# AI evaluation

From `backend/`, run the offline suite:

```sh
PYDANTIC_AI_NO_BANNER=1 .venv/bin/python -m app.modules.evaluate_ai
```

The nine manually annotated synthetic cases cover goods, services, BOQ and
consignee tables, custom financial clauses, reverse auctions, conditional
exemptions, inconsistent turnover amounts, and prompt injection with missing
fields. The annotations record a known clause, category and value. Offline
FunctionModel fixtures emit deterministic extracted records. The conformance
run exercises the PydanticAI output contract, source validation, consolidation,
number handling and score calculation. It cannot measure model accuracy.

The report counts matched expected findings, numeric matches, mandatory
recall, supported checklist claims, the interpretation of conditional
exemptions, valid/rejected citations, unsupported findings, missing categories
and structured outputs. A clause can pass deterministic quote validation and
still fail the independent expected evidence check. Matching is deliberately
strict and a reviewer may need to adjudicate equivalent live phrasing.
Mock latency and token counts are local measurements or SDK estimates.
They are not provider latency or billable usage.

A synthetic live run requires a configured OpenAI model and key, explicit
external-processing approval, input and output token rates, a USD cost budget,
and an operator invocation. At most three cases are permitted per run.
The evaluator strips synthetic answer markers from the external prompts.

```sh
.venv/bin/python -m app.modules.evaluate_ai --live-approved --limit 1
```

No live evaluation was executed for this implementation. No authorized real
GeM PDF was present in the repository. A real-world baseline requires the
previously examined approximately 45-page GeM bid PDF, its actual tender
reference, and approval to process it with the chosen model. Supply it within
ignored `local-data/` with any applicable corrigenda. Record hand-checked
requirements, values and pages before scoring.
