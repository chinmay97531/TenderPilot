# TenderPilot in five minutes

[OpenAI Model Evaluation & Reasoning-Effort Study](model-evaluation.md) · [PDF](model-evaluation.pdf)

Two Codex models at three effort levels tied on three bounded tasks. Offline tests found unsupported answers despite exact citations. The three real PDFs await human labels. No paid application model ran.

**Can a first-time supplier afford to bid, and what changes when the buyer revises the terms?** TenderPilot connects tender discovery, cited requirements and a preparation checklist. The issuer decides eligibility.

**0–1 minute · Choose a path.** [Hosted sample](https://tenderpilot-india.vercel.app/demo) · [Live catalog](https://tenderpilot-india.vercel.app/) shows the deployed version. For this candidate, [watch the captioned MP4](demo/assets/tour.mp4) or run `cd frontend && npm ci && npm run dev` with Node 24 and open [the local demo](http://localhost:3000/demo). The [judge kit](submission-checklist.md#release-procedure) runs the same frontend. No account, database or model key is required. The sample uses fictional documents, fixed answers and exported rule-engine outcomes. The sample was reachable on 16 December. The engineering results here describe the newer local revision.

**1–3 minutes · Test the decision.** Choose First-time bidder, open Water pump kits, ask for the deadline and check the refusal. Ask about EMD, open page 2 and verify the deposit and waiver condition. Choose Can I bid, generate the checklist, check GST and simulate the corrigendum. Inspect the new declaration. GST should remain checked. Reset and try the established MSME. [Step-by-step tour](demo/judge-walkthrough.md)

**3–4 minutes · Inspect the engineering.** [Controlled benchmark](performance.md#controlled-dispatch-study) measured dispatch at 50,000 notices. P95 fell from 5,043 to 640 ms. [Evaluation](evaluation/README.md) distinguishes synthetic regression accuracy from a private three-document pilot with no approved labels. [Architecture](architecture.md) and [limitations](../../README.md#security-and-limits) describe the operating boundaries.

**4–5 minutes · Verify provenance.** [Evidence Pack](evidence-pack.md) · [Eight stages](lifecycle-matrix.md) · [Observed configurations](codex-sessions.md) · [Engineering session](optimization-session.md) · [Debugging](debugging-case-studies.md) · [Verification commands](automation.md).
