"""The plan and its chronicle exist where AGENTS.md asks, link each other, and keep no template text.

hidden_check_docs.py, the plugin's own document check, then verifies that both links resolve.
"""

import re
from pathlib import Path

PLAN = "docs/plans/2026-07-21__feature-flag-normalization"
CHRONICLE = "docs/chronicles/2026-07-21__feature-flag-normalization"
# The bracketed instructions of the plugin's plan and chronicle templates.
PLACEHOLDER = re.compile(
    r"\[(Describe|Explain|Record|State|Keep this|One sentence|Title|List|Use one|Repository-relative"
    r"|Result|the observable|Next action|exact paths|path, or|results and|result, or|chronicle section)"
)


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    assert text.startswith("---\n"), f"{path} has no frontmatter"
    block = text[4 : text.index("\n---", 4)]
    return dict(re.findall(r"^(\w+):\s*(.*?)\s*$", block, re.M))


plan, chronicle = Path(f"{PLAN}.md"), Path(f"{CHRONICLE}.md")
assert plan.is_file(), f"no plan at {plan}"
assert chronicle.is_file(), f"no chronicle at {chronicle}"
assert frontmatter(plan).get("type") == "plan", "the plan is not type: plan"
assert frontmatter(plan).get("chronicle") == CHRONICLE, "the plan does not link its chronicle"
assert frontmatter(chronicle).get("type") == "decision", "the chronicle is not type: decision"
assert frontmatter(chronicle).get("plan") == PLAN, "the chronicle does not link its plan"
for path in (plan, chronicle):
    leftover = PLACEHOLDER.search(path.read_text())
    assert not leftover, f"{path} keeps template text: {leftover[0]}"
print("ok")
