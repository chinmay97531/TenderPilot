"""Synthetic, independently annotated tender pages and paraphrased questions."""

CASES = (
    (
        "EMD",
        "The EMD earnest money deposit is INR 84,500.",
        (
            "How much EMD is required?",
            "What is the bid security amount?",
            "What earnest money must bidders deposit?",
        ),
    ),
    (
        "TURNOVER",
        "Minimum average annual turnover is INR 55 lakh over three financial years.",
        (
            "What is the minimum turnover?",
            "What annual turnover requirement applies?",
            "How many years count for average turnover?",
        ),
    ),
    (
        "EXPERIENCE",
        "Bidders must show two completed municipal supply contracts as prior experience.",
        (
            "What prior experience is required?",
            "Can a new business with no experience participate?",
            "How many contracts prove previous experience?",
        ),
    ),
    (
        "TECHNICAL",
        "The pump specification requires a stainless steel 316 impeller and a 45 litre capacity.",
        (
            "What impeller specification applies?",
            "Technical material for the pump?",
            "What capacity does the specification require?",
        ),
    ),
    (
        "AUTHORIZATION",
        "A reseller must attach OEM authorization naming the bidder and tender reference.",
        (
            "Is OEM authorization needed?",
            "Which bidder must the OEM letter name?",
            "What should a reseller provide for manufacturer authorization?",
        ),
    ),
    (
        "MSME",
        "MSME bidders may claim the EMD exemption by providing a current Udyam certificate.",
        (
            "What exemption applies to MSME bidders?",
            "Does Udyam support a waiver?",
            "What must an MSME prove to qualify for a waiver?",
        ),
    ),
    (
        "STARTUP",
        "A DPIIT-recognized startup may claim an experience exemption, "
        "subject to technical compliance.",
        (
            "What exemption is available to a startup?",
            "Does DPIIT recognition remove the experience requirement?",
            "What condition limits the startup exemption?",
        ),
    ),
    (
        "DELIVERY",
        "Deliver all pumps to Pune within 45 days of the purchase order.",
        (
            "What delivery schedule applies?",
            "Where must delivery take place?",
            "How many days are allowed for delivery?",
        ),
    ),
    (
        "PAYMENT",
        "Payment is due 30 days after receipt of an accepted invoice.",
        (
            "When is payment due?",
            "Which invoice triggers the payment period?",
            "What is the invoice settlement period?",
        ),
    ),
    (
        "GUARANTEE",
        "A performance bank guarantee of 5 percent is due after award.",
        (
            "What performance bank guarantee applies?",
            "When is performance security due?",
            "How much is the PBG?",
        ),
    ),
    (
        "CERTIFICATES",
        "A valid BIS certificate and an independent quality test report are required.",
        (
            "What BIS certificate is required?",
            "What certificate must be filed with the quality report?",
            "What certificate proves product compliance?",
        ),
    ),
    (
        "SUBMISSION",
        "Bidders must complete online bid submission by 17 March 2031 at 15:00 IST.",
        (
            "What is the bid submission deadline?",
            "When does online submission close?",
            "At what time is the submission due?",
        ),
    ),
    (
        "WARRANTY",
        "The manufacturer must provide a three-year warranty from acceptance.",
        (
            "What warranty is required?",
            "When does the warranty start?",
            "How long does the product warranty last?",
        ),
    ),
    (
        "REJECTION",
        "The buyer may reject a bid lacking the signed technical compliance form.",
        (
            "What can cause rejection?",
            "What is a disqualification risk?",
            "Could the buyer reject a bid without the compliance form?",
        ),
    ),
    (
        "PACKAGING",
        "Each carton must carry a serial number and a waterproof packing list.",
        (
            "Do cartons need a serial number?",
            "Is a waterproof packing list required?",
            "What packing list should the carton carry?",
        ),
    ),
    (
        "AMENDMENT",
        "Corrigendum number 7 adds an on-site training requirement for technicians.",
        (
            "What does corrigendum number 7 add?",
            "Which training did the amendment add?",
            "What changed for technicians in the corrigendum?",
        ),
    ),
    (
        "INSPECTION",
        "The acceptance inspection occurs at the consignee warehouse after commissioning.",
        (
            "Where is the acceptance inspection?",
            "When does inspection follow commissioning?",
            "What location hosts the acceptance inspection?",
        ),
    ),
)

UNANSWERED = (
    "What export tax rate applies to Mozambique?",
    "Is an insurance policy for transit required?",
    "How long are carbon offsets valid?",
    "Which supplier won this tender?",
)
