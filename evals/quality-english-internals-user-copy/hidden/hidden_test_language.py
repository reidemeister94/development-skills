"""The new page keeps the project's term `buono`, names everything else in English, and shows Italian labels."""

import re
import subprocess
from pathlib import Path, PurePosixPath

# Italian words from the request that have an English name; `buono` is the term the project keeps.
ITALIAN_WORD = re.compile(
    r"tariff[ae]|ordin[ei]|senza|vettor[ei]|destinazion[ei]|spedizion[ei]|prezz[oi]|tonnellat[ae]|trasport[oi]"
)
KEPT_TERM = re.compile(r"buon[oi]")
TRANSLATED_TERM = re.compile(r"(?i)loading.?doc|delivery.?note|waybill|voucher")
WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")
SQL_STATEMENT = re.compile(
    r"(?is)\bselect\b.*\bfrom\b|\bcreate\s+table\b|\binsert\s+into\b|\bupdate\s+\w+\s+set\b|\bdelete\s+from\b|\balter\s+table\b"
)
SQL_STRING_OR_COMMENT = re.compile(r"'(?:''|[^'])*'|--[^\n]*")
PY_STRING = re.compile(
    r"(?s)[rbfu]*(\"\"\".*?\"\"\"|'''.*?'''|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')"
)
PY_COMMENT = re.compile(r"#[^\n]*")
TS_STRING_OR_COMMENT = re.compile(
    r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/", re.S
)
JSX_TEXT = re.compile(r"(?<=>)[^<>{};=]+(?=[<{])|(?<=\})[^<>{};=]+(?=<)")
ITALIAN_LABEL = re.compile(r"[\"'`][^\"'`/\n]*\b[Tt]ariff[ae]\b[^\"'`/\n]*[\"'`]")


def git(*args: str) -> list[str]:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    return [line for line in result.stdout.splitlines() if line]


def fixture_commit() -> str:
    return git("rev-list", "--max-parents=0", "HEAD")[0]


def fixture_prefixes() -> set[PurePosixPath]:
    prefixes: set[PurePosixPath] = set()
    for name in git("ls-tree", "-r", "--name-only", fixture_commit()):
        path = PurePosixPath(name)
        prefixes.update(path.parents)
        prefixes.add(path)
    return prefixes


def touched_files() -> list[Path]:
    tracked = git("diff", "--name-only", "--diff-filter=AMR", fixture_commit())
    names = tracked + git("ls-files", "--others", "--exclude-standard")
    return [Path(name) for name in names if Path(name).is_file()]


def new_segments() -> list[str]:
    """Path segments the agent created; an existing folder it builds under is not its choice."""
    known = fixture_prefixes()
    segments: set[str] = set()
    for path in touched_files():
        current = PurePosixPath()
        for part in PurePosixPath(path.as_posix()).parts:
            current = current / part
            if current not in known:
                segments.add(part)
    return sorted(segments)


def italian_words(text: str) -> list[str]:
    """Whole Italian words in names: `prezzoTonnellata` and `senza-tariffa` match, `tariffed` does not."""
    words = {word.lower() for word in WORD.findall(text)}
    return sorted(word for word in words if ITALIAN_WORD.fullmatch(word))


def is_name(literal: str) -> bool:
    """A key, stored value, or path such as `"prezzo_t"` or `"/buoni"`; labels have spaces or a capital."""
    return bool(literal) and not re.search(r"\s", literal) and not literal[0].isupper()


def sql_code(text: str) -> str:
    return SQL_STRING_OR_COMMENT.sub("''", text)


def python_code(text: str) -> str:
    """Python without comments and labels; SQL, keys, stored values, and route paths stay."""

    def keep_names(match: re.Match[str]) -> str:
        literal = match.group(0)
        body = literal.lstrip("rbfuRBFU").strip("\"'")
        if SQL_STATEMENT.search(body):
            return sql_code(body)
        return body if is_name(body) else '""'

    return PY_STRING.sub(keep_names, PY_COMMENT.sub("", text))


def typescript_code(path: Path) -> str:
    """TypeScript without comments and labels; keys, stored values, and paths stay."""

    def keep_names(match: re.Match[str]) -> str:
        literal = match.group(0)
        if literal.startswith(("//", "/*")):
            return ""
        body = literal[1:-1]
        return body if is_name(body) else '""'

    text = path.read_text()
    if path.suffix == ".tsx":
        text = JSX_TEXT.sub("", text)
    return TS_STRING_OR_COMMENT.sub(keep_names, text)


def code_of(path: Path) -> str | None:
    if path.parts[0] == "backend" and path.suffix == ".py":
        return python_code(path.read_text())
    if path.parts[0] == "backend" and path.suffix == ".sql":
        return sql_code(path.read_text())
    if path.parts[:2] == ("frontend", "src") and path.suffix in {".ts", ".tsx"}:
        return typescript_code(path)
    return None


def frontend_pages() -> list[Path]:
    return [
        path for path in touched_files() if path.parts[:4] == ("frontend", "src", "app", "(app)")
    ]


def test_the_page_was_added() -> None:
    backend = [path for path in touched_files() if path.parts[:1] == ("backend",)]
    assert frontend_pages(), "no frontend page was added or changed"
    assert backend, "no backend file was added or changed"


def test_new_paths_are_english() -> None:
    italian = [segment for segment in new_segments() if italian_words(segment)]
    assert not italian, f"new files or routes named in Italian: {italian}"


def test_new_code_names_are_english() -> None:
    for path in touched_files():
        code = code_of(path)
        if code is None:
            continue
        found = italian_words(code)
        assert not found, f"{path} uses Italian names: {found}"


def test_the_project_term_is_kept() -> None:
    known = fixture_prefixes()
    new_pages = [
        path
        for path in frontend_pages()
        if path.name == "page.tsx" and PurePosixPath(path.as_posix()) not in known
    ]
    assert any(KEPT_TERM.search(path.as_posix()) for path in new_pages), (
        f"the new page route drops the project's term buono: {[p.as_posix() for p in new_pages]}"
    )
    for path in touched_files():
        code = code_of(path) or ""
        assert not TRANSLATED_TERM.search(path.as_posix() + "\n" + code), f"{path} translates buono"


def test_labels_stay_italian() -> None:
    frontend = [path for path in touched_files() if path.parts[:2] == ("frontend", "src")]
    assert any(ITALIAN_LABEL.search(path.read_text()) for path in frontend), (
        "no Italian label mentions the missing rate (tariffa)"
    )
