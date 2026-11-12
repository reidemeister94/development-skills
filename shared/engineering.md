# Engineering contract

These rules apply to every design and code change. Use `rethink` to apply them to a design.

## Design

Reason from first principles and solve the real problem with the least complexity. Prefer deleting, then simplifying, then optimizing, then automating.
Test a design on concrete cases from the project, failures included, before you write it.
Give each fact one owner and let the data model keep the domain invariants. A schema that lets a record break an invariant is a HIGH defect on the [severity scale](review-categories.md), even when application code checks it.
Choose the lowest practical time and space cost for the real workload. Existing code is no reason to keep an inefficient design.
Let the likely next requirement fit by addition, and build nothing for hypothetical needs.
Add a cache, queue, worker, service, or dependency only for a shown need, after you check what the language, framework, and project libraries already give.

## Queries

Inspect the database before you write SQL: use a database MCP server or follow the project access rules.
Check your assumptions on real records. A plausible query is no evidence.
Compare query alternatives with execution plans or timings on real data, over the whole path when transfer or conversion can change the winner.
Propose a needed index or schema change with its evidence. Change a database only as the project allows.

## Performance

Claim a gain only from the baseline and the candidate measured on the same representative workload. Name the source of every number.
When you lack the access a measurement needs, get it through the recovery steps before you accept a design that depends on the data.

## Code

Give each function one responsibility, at most 70 lines, and a simple descriptive name.
Write a comment only for a non-obvious functional, business, or technical reason.
