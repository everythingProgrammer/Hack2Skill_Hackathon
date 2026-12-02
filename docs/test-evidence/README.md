# Test evidence

One folder per phase. Each holds that phase's "done when" test from the
[build plan](../plan.html), the result, and the logs and screenshots that prove it.

| Phase | Done when | Result |
|---|---|---|
| [Phase 0](phase-0/) | The page shows "backend OK" from the health check | Passed |
| [Phase 1](phase-1/) | Parsed XER data matches the expected-results file | Passed (cloud and Mac) |
| [Phase 2](phase-2/) | Any activity can be found by name or location in under 5 seconds | Passed, slowest 0.83 s |

Where the tests ran:

- Cloud workspace: Linux, Python 3.13, Java 21, Chromium through Playwright.
- Abhinav's MacBook Air: Python 3.12, Java 25, Node 26.
