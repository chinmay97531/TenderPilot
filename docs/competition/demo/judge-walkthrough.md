# A bidder decision in three minutes

[Watch the three-minute take](assets/three-minute-tour.webm) · [Read the narration](narration.md)

From the repository root, run `cd frontend && npm ci && npm run dev` with Node 24, then open [the local demo](http://localhost:3000/demo). With dependencies installed, `make demo` from the root also works. The [hosted sample](https://tenderpilot-india.vercel.app/demo) was reachable on 16 December. This working tree includes later accessibility edits. No account, API, database, key or Docker setup is needed for this tour.

1. Choose **First-time bidder**. Compare the deposit checks on the two lots. Open **Water pump kits**.
2. Expand **New to bidding?** Ask for the deadline. There is no supporting clause. Ask **What is the EMD?** and **Open page 2**. Confirm ₹50,000 and the Udyam proof condition. Press Escape.
3. Select **Can I bid?** Identify the unknown GST status. Choose **Generate checklist**, then check the GST certificate as a rehearsal.
4. Select **Simulate corrigendum**. Read the updated decision, open the amendment and locate the new declaration. The GST check should remain. A check records preparation progress and does not change the sample profile.
5. Reset and try the established MSME. Compare the reason for the exemption. The startup has insufficient deposit budget for the main lot but can explore the school lot.

All notices and bidders are fictional. The question buttons return fixed text and citations. Assessments come from the [Python engine export](../../../backend/scripts/export_demo.py). The checklist is a scripted sample. Progress lives in the current page and resets after 15 minutes, on reload or with Reset demo. For a service-backed alternative see the [isolated HTTPS runbook](../../judge-demo.md).
