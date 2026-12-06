# TenderPilot workspace redesign

Captured with Chromium on 6 December 2026. The worktree was based on `9f41f42`.
The baseline shows the public sign-in and catalog pages on the earlier local
build. The redesigned workspace captures use synthetic account, tender, and
assistant data served locally to the production frontend build.

| View | Earlier desktop | Earlier mobile | Redesigned desktop | Redesigned mobile |
| --- | --- | --- | --- | --- |
| Sign-in | [1440 px](before-sign-in-1440x900.png) | [390 px](before-sign-in-390x844.png) | [1440 px](after-sign-in-1440x900.png) | [390 px](after-sign-in-390x844.png) |
| Workspace dashboard | | | [1440 px](after-dashboard-1440x900.png) | [390 px](after-dashboard-390x844.png) |
| Workspace dashboard, dark theme | | | [1440 px](after-dashboard-dark-1440x900.png) | |
| Tender catalog | [1440 px](before-tenders-1440x900.png) | [390 px](before-tenders-390x844.png) | [1440 px](after-catalog-1440x900.png) | [390 px](after-catalog-390x844.png) |
| Tender detail | | | [1440 px](after-tender-1440x900.png) | [390 px](after-tender-390x844.png) |
| AI assistant | | | [1440 px](after-assistant-1440x900.png) | [390 px](after-assistant-390x844.png) |
| Assistant with evidence panel open | | | [1440 px](after-assistant-evidence-1440x900.png) | |

The browser run checked page scrolling and horizontal overflow for the dashboard,
catalog, tender detail, and assistant at 1920, 1440, 1280, 1024, 768, 430, 390,
and 360 px. It also exercised sign-in against the local fixture API, responsive
navigation and filters, saved-tender removal, notification marking, document
preview, assistant history and citation streaming, and persistent theme selection.
The protected development routes and prototype gallery also rendered at desktop
and mobile widths in separate local runs with synthetic catalog and document
responses.

The fixture run covers browser interactions and API response handling. Live
Google OAuth, S3, and Gemini are outside the scope of these captures.
