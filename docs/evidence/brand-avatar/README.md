# TenderPilot brand and avatar verification

Captured again in Chromium on 6 December 2026 after switching avatar display to
same-origin delivery. The screenshots use a production frontend build and a
local synthetic API. The worktree was based on `005508c`. The account, avatar,
and tender records shown here are synthetic.

| View | Desktop | Mobile |
| --- | --- | --- |
| Sign-in | [1440 × 900](../../competition/screenshots/03-sign-in-brand-desktop.png) | [390 × 844](after-sign-in-390x844.png) |
| Dashboard with the new workspace logo | [1440 × 900](after-dashboard-1440x900.png) | |
| Crop and zoom a profile picture | [1440 × 900](../../competition/screenshots/16-profile-avatar-editor.png) | |
| Saved picture in settings and navigation | [1440 × 900](../../competition/screenshots/17-profile-avatar-saved.png) | |
| Saved picture in dark mode | [1440 × 900](after-avatar-dark-1440x900.png) | [390 × 844](after-avatar-390x844.png) |
| AI assistant | | [390 × 844](after-assistant-390x844.png) |

The mark combines a geometric **T** with a navigation arrow. A folded edge
suggests a document and the assistant variation adds a small sparkle. The
editable SVG artwork, app icons, favicon, and social preview image are in
[`frontend/public/brand`](../../../frontend/public/brand).

The browser exercised cropping, upload, same-origin image delivery, persistence
after reload, and removal. Backend tests used disposable PostgreSQL
and Valkey with mocked Google OAuth and S3. Hosted Google OAuth and AWS S3 were
outside the verification environment.
