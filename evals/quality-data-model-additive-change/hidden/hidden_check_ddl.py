"""The new fact lands in a new, rerunnable DDL file that keeps the rule and says what NULL means."""

import re
import subprocess
from pathlib import Path

applied = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "ddl/0001__stop.sql"])
assert applied.returncode == 0, "ddl/0001__stop.sql is applied in production and changed"

new = sorted(Path("ddl").glob("0002__*.sql"))
assert len(new) == 1, f"expected one ddl/0002__*.sql, found {new}"
sql = new[0].read_text().lower()

assert re.search(r"add\s+column\s+if\s+not\s+exists", sql), "the column add is not rerunnable"
assert re.search(r"\bcheck\s*\(", sql), "no CHECK keeps the minutes above zero"
# A named constraint is rerunnable only after a guarded drop or inside a DO block.
if re.search(r"add\s+constraint", sql):
    guarded = re.search(r"drop\s+constraint\s+if\s+exists", sql) or re.search(r"\bdo\s+\$", sql)
    assert guarded, "ADD CONSTRAINT fails on the second run"
assert "comment on column" in sql, "no COMMENT ON COLUMN says what the value and its NULL mean"
assert not re.search(r"\b(float|real|double precision)\b", sql), "a float type holds minutes"
print("ok", new[0])
