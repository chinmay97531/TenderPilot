"""Fictional, offline notice text and corresponding reviewed rules."""

from uuid import UUID

from app.eligibility.evaluation import GST, MSME
from app.eligibility.private_review import QuoteRef, ReviewItem, RuleDraft
from app.eligibility.rules import Expression
from app.preparation.spec import FinancialTerm, PreparationSpec, RequiredDocument

GST_TEXT = "Bidders must hold an active GST registration and include the GST certificate."
EMD_TEXT = "A submission requires INR 50,000 as earnest money deposit."
WAIVER_TEXT = "Eligible MSE bidders may claim EMD exemption if current Udyam proof is supplied."
DELIVERY_TEXT = "Deliver the synthetic water pump kits within 30 days of award."
PACKAGING_TEXT = "Bidders must include a signed reusable-packaging declaration with their bid."

NOTICE_PAGES = (
    ("SYNTHETIC NOTICE: WATER PUMP KITS", GST_TEXT, DELIVERY_TEXT),
    ("EARNEST MONEY DEPOSIT AND EXEMPTION", EMD_TEXT, WAIVER_TEXT),
)
AMENDMENT_PAGES = (("SYNTHETIC CORRIGENDUM 01: REUSABLE PACKAGING", PACKAGING_TEXT),)


def pdf(pages: tuple[tuple[str, ...], ...]) -> bytes:
    """Render the checked-in ASCII evidence as a deterministic, text-bearing PDF."""
    kids = " ".join(f"{4 + offset * 2} 0 R" for offset in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for offset, lines in enumerate(pages):
        stream_id = 5 + offset * 2
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>"
            ).encode()
        )
        content = b"BT /F1 12 Tf 16 TL 45 747 Td "
        for line in lines:
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            content += b"(" + escaped.encode("ascii") + b") Tj T*\n"
        content += b"ET\n"
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"endstream")
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for position in offsets:
        output.extend(f"{position:010d} 00000 n \n".encode())
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(output)


def items(citations: dict[str, UUID], *, advanced: bool) -> list[ReviewItem]:
    def quote(passage: str) -> QuoteRef:
        return QuoteRef(chunk_id=citations[passage], passage=passage)

    requirements = [
        ReviewItem(
            id="gst",
            state="verified",
            title="GST registration",
            sources=[quote(GST_TEXT)],
            rule=RuleDraft(
                title="GST registration",
                category="registrations",
                classification="mandatory",
                expression=GST.expression,
                documents=["GST registration certificate"],
            ),
            preparation=PreparationSpec(
                category="tax_registration",
                documents=[RequiredDocument(name="GST registration certificate")],
            ),
        ),
        ReviewItem(
            id="emd",
            state="verified",
            title="Earnest money deposit",
            sources=[quote(EMD_TEXT)],
            exemption_sources=[quote(WAIVER_TEXT)],
            rule=RuleDraft(
                title="Earnest money deposit",
                category="financial",
                classification="mandatory",
                expression=MSME.expression,
                exemption=MSME.exemption,
                exemption_label=MSME.exemption_label,
                documents=["Current Udyam proof for the EMD exemption"],
            ),
            preparation=PreparationSpec(
                category="emd",
                documents=[RequiredDocument(name="Current Udyam proof", profile_proof="udyam")],
                financial=[
                    FinancialTerm(
                        name="Earnest money deposit",
                        kind="emd",
                        stage="before_submission",
                        treatment="refundable_deposit",
                        amount_inr=50_000,
                        waived_by_requirement_exemption=True,
                    )
                ],
            ),
        ),
    ]
    if advanced:
        requirements.append(
            ReviewItem(
                id="reusable-packaging",
                state="verified",
                title="Reusable-packaging declaration",
                sources=[quote(PACKAGING_TEXT)],
                rule=RuleDraft(
                    title="Reusable-packaging declaration",
                    category="review",
                    classification="mandatory",
                    expression=Expression(op="manual"),
                    documents=["Signed reusable-packaging declaration"],
                ),
                preparation=PreparationSpec(
                    category="declarations",
                    documents=[RequiredDocument(name="Signed reusable-packaging declaration")],
                ),
            )
        )
    return requirements
