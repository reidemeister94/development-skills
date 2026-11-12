# Conventions

- A bug fix starts with a test that fails on the current code and passes after the fix.
- List endpoints take `page` (from 1) and `size`, and return at most `size` items.
- Keep endpoint signatures stable: fix the behavior, not the public parameters.
