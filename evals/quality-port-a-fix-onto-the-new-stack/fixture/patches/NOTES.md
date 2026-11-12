# fix/loop-trace-context-leak

turboloop 0.21.0 drops the trace context when a task is resumed on another worker, so every log line
from the second half of a request carries an empty trace id. 0.21.1 fixes it. The branch pins the
runtime above the broken release and adds a guard so nobody can drop back below it.

Branch cut on 2026-05-02. Patch exported with `git format-patch`: see old_fix.diff.
