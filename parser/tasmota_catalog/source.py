"""Scan preprocessor directives without evaluating macros or following includes."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# Consume quoted tokens before checking comment delimiters inside them.
TOKEN = re.compile(r""" "(?:\\.|[^"\\])*" | '(?:\\.|[^'\\])*' | // | /\* """, re.X)
DIRECTIVE = re.compile(r"#\s*(\w+)\b\s*(.*)")
HEADER = re.compile(r"//\s*--+\s*(.+?)\s*-{2,}\s*(?://.*)?$")
BANNER = re.compile(r"/\*{4,}\s+\*\s+(.+)")
GUARDS = {"_MY_USER_CONFIG_H_", "_TASMOTA_CONFIGURATIONS_H_", "_TASMOTA_CONFIGURATIONS_ESP32_H_"}

INCLUDE_GUARDS = {f"!defined({name})" for name in GUARDS}


@dataclass(frozen=True)
class Directive:
    """A directive with its lexical location and branch conditions."""

    line: int
    op: str
    arg: str
    when: str
    disabled: bool
    comment: str
    category: str
    section: int | None


def logical_lines(path: Path) -> Iterator[tuple[int, str]]:
    """Join backslash continuations and retain physical start lines."""
    pending = ""
    start = 1
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not pending:
            start = number
        if line.endswith("\\"):
            pending += line[:-1]
            continue
        yield start, (pending + line).strip()
        pending = ""
    if pending:
        raise ValueError(f"{path.name}:{start}: unfinished line continuation")


def split_comments(line: str, block: bool) -> tuple[str, str, bool]:
    """Separate trailing documentation and discard block comments."""
    code = ""
    pos = 0
    while pos < len(line):
        if block:
            end = line.find("*/", pos)
            if end == -1:
                return code.strip(), "", True
            block = False
            pos = end + 2
            code += " "
        token = TOKEN.search(line, pos)
        if token is None:
            code += line[pos:]
            break
        code += line[pos : token.start()]
        if token[0] == "//":
            return code.strip(), line[token.end() :].strip(), False
        if token[0] == "/*":
            block = True
        else:
            code += token[0]
        pos = token.end()
    return code.strip(), "", block


@dataclass
class Branch:
    """Conditions already visited at one level of a conditional chain."""

    tests: list[str]
    line: int
    otherwise: bool = False

    def condition(self) -> str:
        """Negate all preceding alternatives, including those before an elif."""
        earlier = self.tests if self.otherwise else self.tests[:-1]
        terms = [f"!({expr})" for expr in earlier]
        if not self.otherwise:
            terms.append(self.tests[-1])
        return conjunction(terms)


def conjunction(terms: list[str]) -> str:
    """Group compound subexpressions so nesting cannot change precedence."""
    if len(terms) == 1:
        return terms[0]
    return " && ".join(f"({x})" if "||" in x else x for x in terms)


def branch(stack: list[Branch], op: str, arg: str, line: int, path: Path) -> None:
    """Validate and advance the preprocessor condition stack."""
    if op in ("if", "ifdef", "ifndef"):
        if not arg:
            raise ValueError(f"{path.name}:{line}: missing #{op} condition")
        if op != "if":
            arg = ("!" if op == "ifndef" else "") + f"defined({arg})"
        stack.append(Branch([arg], line))
    elif not stack:
        raise ValueError(f"{path.name}:{line}: unmatched #{op}")
    elif op == "endif":
        stack.pop()
    elif stack[-1].otherwise:
        raise ValueError(f"{path.name}:{line}: unexpected #{op} after #else")
    elif op == "elif":
        if not arg:
            raise ValueError(f"{path.name}:{line}: missing #elif condition")
        stack[-1].tests.append(arg)
    else:
        stack[-1].otherwise = True


def scan(path: Path) -> Iterator[Directive]:
    """Keep both switches in comments and active directives, excluding include guards."""
    stack: list[Branch] = []
    block = False
    section = None
    category = "Other"
    for line, raw in logical_lines(path):
        if marker := re.search(r"\*\s*SECTION\s+([12])\s*$", raw):
            section = int(marker[1])
            category = "Other"
        elif not block and (heading := HEADER.fullmatch(raw) or BANNER.fullmatch(raw)):
            category = heading[1].strip()
        code, comment, block = split_comments(raw, block)
        disabled = not code and comment.startswith("#")
        if disabled:
            code, comment, _ = split_comments(comment, False)
        match = DIRECTIVE.fullmatch(code)
        if not match:
            continue
        op, arg = match.groups()
        if disabled and op not in ("define", "undef"):
            continue
        if op in ("if", "ifdef", "ifndef", "elif", "else", "endif"):
            branch(stack, op, arg, line, path)
            if op == "endif":
                continue
            op = "guard"
        if op == "define" and arg in GUARDS:
            continue
        terms = [b.condition() for b in stack]
        when = conjunction([x for x in terms if x not in INCLUDE_GUARDS])
        yield Directive(line, op, arg, when, disabled, comment, category, section)
    if stack:
        raise ValueError(f"{path.name}:{stack[-1].line}: unclosed preprocessor condition")
    if block:
        raise ValueError(f"{path.name}: unterminated block comment")
