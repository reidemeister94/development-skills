# Review Severity

Use this scale for every review surface:

- **CRITICAL** — merging causes an immediate production incident, reachable security breach, data loss, corruption, or broken build.
- **HIGH** — a serious reachable defect: broken core behavior, request or job crash, unversioned breaking contract, leak, concurrency bug, or security weakness. A schema or contract that lets a record break a domain invariant is also HIGH.
- **MEDIUM** — no immediate outage, but reliability, performance, or maintainability is materially worse: missing boundary handling, N+1 query, test gap, poor abstraction, or duplicated logic.
- **LOW** — readability or codified style only.

CRITICAL and HIGH must be fixed before merge and are the only auto-fix and inline-PR tiers. MEDIUM and LOW are reported for the author and are not fixed unless the user asks.

Posted review comments use the finding shape of the [staff reviewer](../agents/staff-reviewer.md#output).
