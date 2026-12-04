"""Hand-reviewed, synthetic business/tender comparisons for Phase 8."""

from dataclasses import dataclass
from datetime import date

from app.accounts.profile import ProfileData
from app.eligibility.rules import Citation, Expression, Overall, RequirementStatus, Rule

ON = date(2030, 6, 1)


def rule(
    expression: Expression,
    *,
    ident: str = "criterion",
    quote: str = "The bidder must meet the reviewed condition.",
) -> Rule:
    return Rule(
        id=ident,
        title=ident.replace("_", " ").title(),
        category="review",
        classification="mandatory",
        expression=expression,
        evidence=[
            Citation(
                title="Synthetic reviewed notice",
                url="https://example.test/synthetic-notice.pdf",
                page=2,
                quote=quote,
            )
        ],
    )


EMD = rule(
    Expression(op="gte", field="emd_budget", value=50_000),
    ident="emd",
    quote="A submission requires INR 50,000 as earnest money deposit.",
)
TURNOVER = rule(
    Expression(op="gte", field="turnover_average", value=2_500_000, years=[2022, 2023, 2024]),
    ident="average_turnover",
    quote="Minimum average turnover is INR 25 lakh in FY 2022–23 to 2024–25.",
)
YEARS = rule(Expression(op="gte", field="relevant_years", value=3), ident="relevant_experience")
GST = rule(Expression(op="exists", field="gst"), ident="gst")
STARTUP = YEARS.model_copy(
    update={
        "exemption": Expression(
            op="all_of",
            children=[
                Expression(op="exists", field="dpiit"),
                Expression(op="exists", field="dpiit_proof"),
            ],
        ),
        "exemption_label": "Documented DPIIT startup experience relaxation",
        "exemption_evidence": [
            Citation(
                title="Synthetic startup schedule",
                url="https://example.test/synthetic-notice.pdf",
                page=3,
                quote=(
                    "The experience condition is waived for a DPIIT startup "
                    "that submits current proof."
                ),
            )
        ],
    }
)
MSME = EMD.model_copy(
    update={
        "exemption": Expression(
            op="all_of",
            children=[
                Expression(op="exists", field="udyam"),
                Expression(op="exists", field="udyam_proof"),
            ],
        ),
        "exemption_label": "Udyam-backed EMD exemption",
        "exemption_evidence": [
            Citation(
                title="Synthetic MSE terms",
                url="https://example.test/synthetic-notice.pdf",
                page=3,
                quote=(
                    "Eligible MSE bidders may claim EMD exemption if "
                    "current Udyam proof is supplied."
                ),
            )
        ],
    }
)
OEM = rule(
    Expression(
        op="any_of",
        children=[
            Expression(op="exists", field="oem"),
            Expression(op="exists", field="authorized_reseller"),
        ],
    ),
    ident="oem",
)
CERT = rule(
    Expression(op="valid_on_date", field="certification", certification_kind="BIS", scope="pump"),
    ident="bis",
)
COMPOSITE = rule(
    Expression(
        op="all_of",
        children=[Expression(op="exists", field="pan"), Expression(op="exists", field="gst")],
    ),
    ident="pan_and_gst",
)
CONDITIONAL = rule(
    Expression(
        op="conditional",
        children=[
            Expression(op="equals", field="business_type", value="private_limited"),
            Expression(op="exists", field="gst"),
        ],
    ),
    ident="conditional_gst",
).model_copy(update={"classification": "conditional"})


def profile(**data: object) -> ProfileData:
    return ProfileData.model_validate(data)


def financial(amount: str) -> dict[str, object]:
    return {
        "turnover": [{"start_year": year, "turnover_inr": amount} for year in [2022, 2023, 2024]]
    }


@dataclass(frozen=True)
class Case:
    name: str
    declaration: ProfileData
    rules: tuple[Rule, ...]
    expected: tuple[RequirementStatus, ...]
    overall: Overall
    complete: bool = True


CASES = (
    Case(
        "individual / goods",
        profile(),
        (GST,),
        ("information_required",),
        "more_information_required",
    ),
    Case(
        "sole trader / services",
        profile(
            business={"business_type": "sole_proprietorship", "name": "Synthetic Sole"},
            registrations=[{"kind": "gst", "status": "not_available"}],
        ),
        (GST,),
        ("not_satisfied",),
        "requirements_not_met",
    ),
    Case(
        "DPIIT startup / experience",
        profile(
            experience={"relevant_years": "1"},
            registrations=[
                {"kind": "dpiit", "status": "available", "supporting_document": "available"}
            ],
        ),
        (STARTUP,),
        ("exempted",),
        "potentially_eligible",
    ),
    Case(
        "MSME / EMD preparation",
        profile(
            financials={"emd_budget_inr": "30000"},
            registrations=[
                {"kind": "udyam", "status": "available", "supporting_document": "available"},
                {"kind": "gst", "status": "available"},
            ],
        ),
        (MSME, GST),
        ("exempted", "satisfied"),
        "potentially_eligible",
    ),
    Case(
        "established / strict financial threshold",
        profile(financials=financial("2500000")),
        (TURNOVER,),
        ("satisfied",),
        "potentially_eligible",
    ),
    Case(
        "OEM / BOQ",
        profile(capabilities={"oem": "available"}),
        (OEM,),
        ("satisfied",),
        "potentially_eligible",
    ),
    Case(
        "reseller / custom bid",
        profile(capabilities={"oem": "not_available", "authorized_reseller": "available"}),
        (OEM,),
        ("satisfied",),
        "potentially_eligible",
    ),
    Case(
        "insufficient turnover",
        profile(financials=financial("1500000")),
        (TURNOVER,),
        ("not_satisfied",),
        "requirements_not_met",
    ),
    Case(
        "insufficient experience",
        profile(experience={"relevant_years": "1"}),
        (YEARS,),
        ("not_satisfied",),
        "requirements_not_met",
    ),
    Case(
        "incomplete profile / missing source",
        profile(),
        (COMPOSITE, GST.model_copy(update={"source_status": "incomplete"})),
        ("information_required", "source_incomplete"),
        "manual_review_required",
        False,
    ),
    Case(
        "expired certification",
        profile(
            certifications=[
                {
                    "kind": "BIS",
                    "scope": "pump",
                    "issuer": "Synthetic issuer",
                    "status": "available",
                    "issued_on": "2025-01-01",
                    "expires_on": "2029-12-01",
                }
            ]
        ),
        (CERT,),
        ("not_satisfied",),
        "requirements_not_met",
    ),
    Case(
        "conflicting declarations and tender terms",
        profile(
            certifications=[
                {
                    "kind": "BIS",
                    "scope": "pump",
                    "issuer": "Synthetic issuer",
                    "status": "available",
                    "issued_on": "2025-01-01",
                    "expires_on": "2031-01-01",
                },
                {"kind": "BIS", "scope": "pump", "status": "not_available"},
            ]
        ),
        (CERT, GST.model_copy(update={"source_status": "conflict"})),
        ("manual_review_required", "source_conflict"),
        "manual_review_required",
    ),
    Case(
        "conditional rule and EMD gap",
        profile(
            business={"business_type": "sole_proprietorship", "name": "Synthetic Supplier"},
            financials={"emd_budget_inr": 30000},
            experience={"relevant_years": 5},
        ),
        (CONDITIONAL, EMD, YEARS),
        ("not_applicable", "not_satisfied", "satisfied"),
        "potentially_eligible",
    ),
    Case(
        "unverified startup exemption",
        profile(
            experience={"relevant_years": 0},
            registrations=[{"kind": "dpiit", "status": "available"}],
        ),
        (STARTUP,),
        ("conditional",),
        "more_information_required",
    ),
    Case(
        "missing turnover financial year",
        profile(
            financials={
                "turnover": [
                    {"start_year": 2022, "turnover_inr": 3000000},
                    {"start_year": 2023, "turnover_inr": 3000000},
                ]
            }
        ),
        (TURNOVER,),
        ("information_required",),
        "more_information_required",
    ),
)
