"""Annotated synthetic passages. Queries never leave the offline fixture."""

CASES = (
    ("EMD", "The EMD earnest money deposit is INR 80,000.", "earnest money EMD"),
    ("TURNOVER", "Average annual turnover must be INR 40 lakh.", "annual turnover"),
    (
        "EXPERIENCE",
        "Three years of prior experience in similar supply contracts are required.",
        "prior experience",
    ),
    (
        "TECHNICAL",
        "The pump specification requires a stainless steel impeller.",
        "stainless steel impeller",
    ),
    (
        "CERTIFICATES",
        "A valid BIS certification and ISO certificate are mandatory.",
        "BIS certificate",
    ),
    ("SUBMISSION", "The bid submission deadline is 18 April 2031.", "bid submission deadline"),
    ("PAYMENT", "Payment is due within thirty days after invoicing.", "payment after invoicing"),
    ("DELIVERY", "Delivery to Pune must occur within sixty days of the order.", "delivery Pune"),
    ("EXEMPTIONS", "Recognized startups may claim a documented exemption.", "startup exemption"),
    ("CORRIGENDUM", "Corrigendum 4 extends the warranty to three years.", "warranty corrigendum"),
)
