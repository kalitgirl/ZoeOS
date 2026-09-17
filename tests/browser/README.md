# Painted avatar browser acceptance

This suite runs the real ZoeOS web shell and canvas renderer in desktop Chromium,
phone-sized Chromium and phone-sized WebKit. WebKit emulation is not a real
iPhone or native-app test. The suite is separate from the deterministic Node
tests, which stub canvas drawing.

From this directory:

```sh
npm ci
npx playwright install --with-deps chromium webkit
npm test
```

`npm run list` checks collection without starting a browser. `npm run report`
opens the HTML report after an actual run. The workflow **ZoeOS painted avatar
browser acceptance** runs on relevant pull requests and supports manual runs
after it is present on the repository's default branch.

The test-only server starts on loopback port 8876, uses the shipped handlers and
assets, blanks model/voice provider configuration, and isolates its learning
ledger in a temporary directory. It only accepts local avatar-event POSTs. Chat,
code application and voice-generation requests are rejected. An existing server
on that port is not reused. Do not point these tests at a production app.

Checks cover visible coloured canvas pixels, viewport bounds, the same canvas
across workspaces, reachable movement buttons, actual travel, interruption while
typing, compact placement, absence of manual Pause/Resume and Move aside buttons,
reduced motion and viewport rotation. The desktop gait sequence records stroll, walk, brisk, tiptoe, run and
skip. Each run saves screenshots and videos; failed runs also save traces.

Agent task-entry checks also verify that choosing a task prompt focuses the
shared input without submitting an execution request.

There are 27 collected cases: 23 applicable runs and 4 explicit project skips.
The suite does not judge likeness or how natural the gait looks. Review its
videos for foot sliding, awkward turns, limb deformation and pacing. It does not
measure physical-device frame rate, open an iOS keyboard, test audio hardware,
or certify Xcode/native WebView integration.

## Integration validation

GitHub runs the real browser suite; the local in-app browser has also reached
the preview. The first integration run found two mobile test-setup failures:
scrolling to the heading did not move the new full-width room out of view.
The test now scrolls to the runtime panels and verifies the room is off-screen
before asserting compact presence. See the [dated integration record](../../docs/FEATURE_INTEGRATION_2026-09-17.md)
and the pull request's exact-head checks for results, not historical candidate
collection-only claims. A passing suite does not certify natural motion or likeness.

Configuration follows Playwright's [web server setup](https://playwright.dev/docs/test-webserver)
and [test configuration](https://playwright.dev/docs/test-configuration) guidance.
