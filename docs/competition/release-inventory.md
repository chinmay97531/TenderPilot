# Release inventory · Codex · 16 December 2026 · 8c66fc4 + working tree

The previous 39 changed and 78 new files were already included in the clean starting revision. This inventory concerns the incremental changes. No staging or publication performed.

## Suggested logical groups

1. **Dispatch and ranking** — backend/app/alerts/service.py, eligibility/recommendations.py and repositories/tenders.py with backend/tests/test_phase12_worker_data.py. Application changes and isolation regressions.
2. **Document grounding** — backend/app/assistant/evidence.py, backend/scripts/review_corpus.py, backend/tests/competition_evaluation.py and test_evaluation_metrics.py, scripts/competition/retrieval.py and the matching Make targets. No production migration, provider or environment change.
3. **Frontend and browser verification** — frontend/package.json and lockfile, scripts/accessibility.mjs, bidder.mjs and demo.mjs, src/app/demo/page.tsx, components/layout/workspace-chrome.tsx, features/account/avatar.tsx and providers/app-providers.tsx. Keep the lockfile and helper with the changes. Include the test-browsers Make target.
4. **Judge kit and evidence** — README, Makefile, scripts/competition/check.py, exercises.py and release.py, competition Markdown and both controlled benchmark JSON files. The JSON summaries are generated, reviewed and intended for publication. The scripts and cross-linked documents must travel together.
5. **Media** — demo/assets/tour-poster.png, tour.en.srt, tour.en.vtt and tour.mp4. These use fictional footage, title cards and a caption track. The MP4 is approximately 1.8 MiB and fits a normal repository. Preserve the earlier WebM. Review media and rights before publishing. No separate raw video or temporary frame exports are needed.

## Keep private

Keep all of local-data and .verification ignored, including PDFs, source metadata, inventory, review CSV, both pilot results, model exercises, package caches, extracted archives, logs, plans and browser binaries. Do not include .env files, account information, transcripts, Codex databases, node_modules, .next, .venv or provider credentials. The generated judge ZIP is a reviewed release attachment candidate only. Keep it out of source control.

The judge packager restricts inputs to frontend configuration, versioned source and the explicitly reviewed browser helper. Two builds produced SHA-256 `97502e3708ec85989479db07d6702eaba2c264a5917a12da3abecb046d560b0a`. All 176 entries passed ZIP integrity checks. Every non-guide entry matched the public input file. The generated guide contains only setup and scenario instructions. A fresh ignored extraction passed npm ci, production compilation, the eligibility fixture and 12 Chromium walkthroughs. Installation needs registry access. Only the sample route runs without application services.

Final scan counted 35 modified and 16 new files, including the supplemental synthetic results and report under evaluation/optimized. Include those generated public fixtures with the evidence. No temporary or private files were found in the Git change list. Changed-text pattern checks and Git whitespace checks passed. Inspect the exact release set again before publication. Automated checks cannot establish all redistribution rights.
