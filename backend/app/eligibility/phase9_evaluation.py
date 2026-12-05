"""Annotated deterministic eligibility cases for Phase 9."""

from datetime import date

from app.accounts.profile import ProfileData
from app.eligibility.evaluation import CASES as PRIOR
from app.eligibility.evaluation import EMD, GST, MSME, OEM, STARTUP, Case, profile, rule
from app.eligibility.rules import Expression, Overall

ON = date(2025, 8, 1)
CAPITAL = rule(Expression(op="between", field="working_capital", value=["10", "30"], unit="lakh"))
NET = rule(Expression(op="gte", field="net_worth", value="1", unit="crore"))
DATED = rule(Expression(op="lte", field="established_on", value="2021-04-01"))
FY = rule(
    Expression(op="gte", field="turnover_minimum", value="25", unit="lakh", years=[2022, 2023])
)
LOCATION = rule(Expression(op="contains", field="delivery_locations", value="Pune"))
PROJECTS = rule(
    Expression(
        op="gte",
        field="completed_projects",
        scope="pump supply",
        value=2,
        period_start=date(2022, 1, 1),
    )
)
CONDITIONAL = OEM.model_copy(
    update={
        "classification": "conditional",
        "expression": Expression(
            op="conditional",
            children=[
                Expression(op="equals", field="business_type", value="sole_proprietorship"),
                Expression(op="exists", field="authorized_reseller"),
            ],
        ),
    }
)


def amount(which: str, value: str | None) -> ProfileData:
    return profile(financials={which: value})


def registration(kind: str, status: str, proof: str = "unknown", **details: str) -> dict[str, str]:
    return {"kind": kind, "status": status, "supporting_document": proof, **details}


def turnover(first: str, second: str | None) -> ProfileData:
    amounts = [{"start_year": 2022, "turnover_inr": first}]
    if second is not None:
        amounts.append({"start_year": 2023, "turnover_inr": second})
    return profile(financials={"turnover": amounts})


def condition(business_type: str, status: str) -> ProfileData:
    return profile(
        business={"business_type": business_type}, capabilities={"authorized_reseller": status}
    )


def project(scope: str, completed_on: str) -> dict[str, str]:
    return {
        "title": "Synthetic past contract",
        "scope": scope,
        "customer_category": "government",
        "completed_on": completed_on,
    }


PASSED: Overall = "potentially_eligible"
FAILED: Overall = "requirements_not_met"
UNKNOWN: Overall = "more_information_required"
REVIEW: Overall = "manual_review_required"
ROWS: list[Case] = [
    Case(
        "capital lower boundary",
        amount("working_capital_inr", "1000000"),
        (CAPITAL,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "capital upper boundary",
        amount("working_capital_inr", "3000000"),
        (CAPITAL,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "capital below lower",
        amount("working_capital_inr", "999999.99"),
        (CAPITAL,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "capital above upper",
        amount("working_capital_inr", "3000000.01"),
        (CAPITAL,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "capital missing",
        amount("working_capital_inr", None),
        (CAPITAL,),
        ("information_required",),
        UNKNOWN,
    ),
    Case(
        "net worth exact crore", amount("net_worth_inr", "10000000"), (NET,), ("satisfied",), PASSED
    ),
    Case(
        "net worth below crore",
        amount("net_worth_inr", "9999999.99"),
        (NET,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "net worth unknown",
        amount("net_worth_inr", None),
        (NET,),
        ("information_required",),
        UNKNOWN,
    ),
    Case(
        "establishment early",
        profile(business={"established_on": "2000-05-01"}),
        (DATED,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "establishment inclusive",
        profile(business={"established_on": "2021-04-01"}),
        (DATED,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "new business too recent",
        profile(business={"established_on": "2021-04-02"}),
        (DATED,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "planning without date",
        profile(business={"registration_stage": "planning"}),
        (DATED,),
        ("information_required",),
        UNKNOWN,
    ),
    Case(
        "each turnover year at threshold",
        turnover("2500000", "2500000"),
        (FY,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "single low year cannot average away",
        turnover("10000000", "2499999.99"),
        (FY,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "partial FY coverage", turnover("2500000", None), (FY,), ("information_required",), UNKNOWN
    ),
    Case("zero turnover declaration", turnover("0", "2500000"), (FY,), ("not_satisfied",), FAILED),
    Case(
        "declared delivery location",
        profile(capabilities={"delivery_locations": ["Pune"]}),
        (LOCATION,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "different delivery declaration",
        profile(capabilities={"delivery_locations": ["Nashik"]}),
        (LOCATION,),
        ("manual_review_required",),
        REVIEW,
    ),
    Case("delivery unspecified", profile(), (LOCATION,), ("information_required",), UNKNOWN),
    Case(
        "sole trader with authorization",
        condition("sole_proprietorship", "available"),
        (CONDITIONAL,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "sole trader missing authorization",
        condition("sole_proprietorship", "unknown"),
        (CONDITIONAL,),
        ("conditional",),
        UNKNOWN,
    ),
    Case(
        "sole trader refused authorization",
        condition("sole_proprietorship", "not_available"),
        (CONDITIONAL,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "other business outside condition",
        condition("individual", "not_available"),
        (CONDITIONAL,),
        ("not_applicable",),
        REVIEW,
    ),
    Case("projects missing", profile(), (PROJECTS,), ("information_required",), UNKNOWN),
    Case(
        "projects matched within period",
        profile(
            experience={
                "completed_projects": [
                    project("pump supply", "2023-02-12"),
                    project("pump supply", "2024-02-12"),
                ]
            }
        ),
        (PROJECTS,),
        ("satisfied",),
        PASSED,
    ),
    Case(
        "mixed similar and unrelated projects",
        profile(
            experience={
                "completed_projects": [
                    project("pump supply", "2023-02-12"),
                    project("electrical panel", "2024-02-12"),
                ]
            }
        ),
        (PROJECTS,),
        ("manual_review_required",),
        REVIEW,
    ),
    Case(
        "projects outside stated period",
        profile(
            experience={
                "completed_projects": [
                    project("pump supply", "2018-02-12"),
                    project("pump supply", "2019-02-12"),
                ]
            }
        ),
        (PROJECTS,),
        ("manual_review_required",),
        REVIEW,
    ),
    Case(
        "GST expired",
        profile(
            registrations=[
                registration("gst", "available", expires_on="2024-07-31"),
            ]
        ),
        (GST,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "GST paperwork in progress",
        profile(
            registrations=[
                registration("gst", "in_progress"),
            ]
        ),
        (GST,),
        ("information_required",),
        UNKNOWN,
    ),
    Case(
        "startup explicitly inapplicable",
        profile(
            experience={"relevant_years": 0}, registrations=[registration("dpiit", "not_available")]
        ),
        (STARTUP,),
        ("not_satisfied",),
        FAILED,
    ),
    Case(
        "startup recognition without proof",
        profile(
            experience={"relevant_years": 0}, registrations=[registration("dpiit", "available")]
        ),
        (STARTUP,),
        ("conditional",),
        UNKNOWN,
    ),
    Case(
        "MSME documentation missing",
        profile(
            financials={"emd_budget_inr": "0"}, registrations=[registration("udyam", "available")]
        ),
        (MSME, GST),
        ("conditional", "information_required"),
        UNKNOWN,
    ),
    Case(
        "MSME waiver with separate GST blocker",
        profile(
            financials={"emd_budget_inr": "0"},
            registrations=[
                registration("udyam", "available", "available"),
                registration("gst", "not_available"),
            ],
        ),
        (MSME, GST),
        ("exempted", "not_satisfied"),
        FAILED,
    ),
    Case(
        "unmet mandatory EMD readiness blocks a positive private result",
        profile(
            financials={"emd_budget_inr": "0"}, registrations=[registration("gst", "available")]
        ),
        (EMD, GST),
        ("not_satisfied", "satisfied"),
        FAILED,
    ),
    Case(
        "incomplete source prevents positive",
        amount("net_worth_inr", "10000000"),
        (NET,),
        ("satisfied",),
        REVIEW,
        complete=False,
    ),
    Case(
        "conflicting turnover clause",
        turnover("3000000", "3000000"),
        (FY.model_copy(update={"source_status": "conflict"}),),
        ("source_conflict",),
        REVIEW,
    ),
    Case(
        "optional shortfall remains visible",
        profile(
            financials={"working_capital_inr": "0"},
            registrations=[registration("gst", "available")],
        ),
        (
            CAPITAL.model_copy(update={"classification": "optional"}),
            GST,
        ),
        ("not_satisfied", "satisfied"),
        PASSED,
    ),
]
CASES = (*PRIOR, *ROWS)
