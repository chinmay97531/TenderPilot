# Recording the walkthrough

[H.264 edition](assets/tour.mp4) · [Poster](assets/tour-poster.png) · [WebVTT](assets/tour.en.vtt) · [SRT](assets/tour.en.srt). The silent MP4 overlays original title and closing cards at 0–4 and 170–180 seconds. The newly written captions describe the existing 15 December footage. The research status on the recorded card predates the private pilot.

Start from a clean browser context without account data or other tabs. Record only the application viewport. Turn off notifications and check the file for identifying details before release. Use [the script](demo-script.md) for a narrated edit. The [three-minute take](assets/tour.mp4) is silent, with real browser actions and three evidence cards from 125 to 170 seconds. [Narration](narration.md) is separate. The [short capture](assets/walkthrough.webm) shows the interactions alone.

From frontend after npm ci, run

```sh
npx playwright install chromium --only-shell
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1 npm run build
npm run test:e2e -- --capture
npm run test:e2e -- --record
```

[Automation](../../../frontend/scripts/demo.mjs) starts its own standalone server on an automatically assigned loopback port and points API calls to an unavailable loopback endpoint. Capture refreshes the selected synthetic screenshots and WebM in assets. Run without --capture for a regression test without publishing files. The [paced recorder](../../../frontend/scripts/record.mjs) reads the ledger and synthetic report for evidence shots. Allow three minutes for `--record`. It writes raw footage to `.verification/judge-tour/three-minute-tour.webm` outside the public assets. Avoid browser chrome, shell history, environment output, real accounts and operator consoles. Keep the disclosure about mock providers in the final cut.

## Original recording

The source WebM for the MP4 remains in [revision a10ae7d](https://github.com/chinmay97531/TenderPilot/blob/a10ae7d64be4353ddae2c9873cfe489e9ebf0cec/docs/competition/demo/assets/three-minute-tour.webm). Its SHA-256 is `a4a10b3b8f66f643d1eba878e44b46efc76dc0094637b94560c0b2cf19ec0f57`. A new recording uses the current build and will have a different digest.
