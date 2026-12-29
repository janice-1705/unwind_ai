import ast
import re
from typing import Any, Optional, Set, Tuple

# Safe generic probe returned if Gemini fails verification twice
FALLBACK_MESSAGE = (
    "Walk through your code line by line with a small sample input. "
    "At which exact line does the actual value of your variables diverge from what you expected?"
)

# Mutating methods in Python that often constitute a direct fix
MUTATING_METHODS = (
    "append", "insert", "pop", "remove", "sort", "reverse", "extend", "clear", "update"
)

ALLOWED_HINT_TYPES = {"socratic_probe", "line_annotation", "pseudocode_scaffold"}

# Valid Python constructs that indicate runnable code rather than plain-English pseudo-code.
BLOCKED_AST_NODES = (
    ast.Assign,
    ast.AugAssign,
    ast.AnnAssign,
    ast.Return,
    ast.Delete,
    ast.Import,
    ast.ImportFrom,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.If,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Raise,
    ast.Break,
    ast.Continue,
    ast.Pass,
    ast.Yield,
    ast.YieldFrom,
    ast.Lambda,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.GeneratorExp,
)

# Matches Python assignments outside backticks (=, +=, -=, etc.) while ignoring ==, !=, <=, >=
UNBACKTICKED_ASSIGN_RE = re.compile(
    r"\b[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\s*(?:[+\-*/%&|^]|//|\*\*)?=(?!=)\s*\S"
)
MUTATING_METHOD_RE = re.compile(r"\.(" + "|".join(MUTATING_METHODS) + r")\s*\(")
DEF_SIGNATURE_RE = re.compile(r"\bdef\s+[A-Za-z_][A-Za-z0-9_]*\s*\(")
LIST_PREFIX_RE = re.compile(
    r"^(?:[-*•]\s+|\d+[.)]\s+|step\s*\d+\s*[:.-]\s*)",
    re.IGNORECASE,
)


def _is_runnable_python_line(line: str) -> bool:
    """
    Returns True if a plain-text line parses as a Python statement/call/comprehension.
    Appends 'pass' so incomplete block headers like `for i in range(n):` are still caught.
    """
    candidate = LIST_PREFIX_RE.sub("", line.strip())
    if not candidate:
        return False

    attempts = [candidate]
    if candidate.endswith(":"):
        attempts.append(f"{candidate} pass")
        if candidate.startswith("elif "):
            attempts.append(f"if True: pass\n{candidate} pass")

    for attempt in attempts:
        try:
            tree = ast.parse(attempt, mode="exec")
        except (SyntaxError, ValueError):
            continue

        for node in ast.walk(tree):
            if isinstance(node, BLOCKED_AST_NODES):
                return True
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                return True

    return False


def _verify_citations(
    hint: Any,
    allowed_citations: Optional[Set[str]],
) -> Tuple[bool, str]:
    """
    Rule 6: Citation allowlist check.
    - allowed_citations is None: RAG not run; skip check (keeps Step 3 tests working).
    - allowed_citations is set(): RAG returned no docs; citations must be empty.
    - allowed_citations is non-empty: every returned citation must be in the set.
    """
    if allowed_citations is None:
        return True, ""

    raw_citations = getattr(hint, "citations", None)
    if raw_citations is None:
        raw_citations = []
    if not isinstance(raw_citations, list):
        return False, "Rule 6 violated: 'citations' must be a list of strings."

    for item in raw_citations:
        if not isinstance(item, str):
            return False, "Rule 6 violated: Every citation must be a string."
        clean_cit = item.strip()
        if not allowed_citations:
            return (
                False,
                "Rule 6 violated: No docs were retrieved, so 'citations' must be empty ([]).",
            )
        if clean_cit not in allowed_citations:
            return (
                False,
                f"Rule 6 violated: Citation '{clean_cit}' is not in the retrieved allowlist: "
                f"{sorted(allowed_citations)}.",
            )

    return True, ""


def verify_hint(
    hint: Any,
    student_code: str,
    mode: str = "hint",
    solution_unlocked: bool = False,
    allowed_citations: Optional[Set[str]] = None,
) -> Tuple[bool, str]:
    """
    Validates a Gemini output against mode authorization, 5 deterministic anti-leak rules,
    and Rule 6 citation allowlist verification. Returns (is_valid, failure_reason).
    """
    # Rule 0: Server-owned mode check — LLM output can never unlock its own bypass
    if mode == "reveal_solution":
        if not solution_unlocked:
            return False, "Rule 0 violated: Solution requested before 3 completed rounds."
        if hint.hint_type != "solution":
            return False, "Rule 0 violated: Expected hint_type='solution' in reveal_solution mode."
        if not (hint.solution or "").strip():
            return False, "Rule 0 violated: Solution field cannot be empty in reveal_solution mode."
        return _verify_citations(hint, allowed_citations)

    # Rule 1: Structural polarity — non-solution modes must match allowed types and keep solution empty
    if mode == "hint" and hint.hint_type not in ALLOWED_HINT_TYPES:
        return False, f"Rule 1 violated: Unexpected hint_type `{hint.hint_type}` for hint mode."
    if mode == "explain" and hint.hint_type != "explain":
        return False, f"Rule 1 violated: Expected hint_type='explain', got `{hint.hint_type}`."
    if (hint.solution or "").strip():
        return False, "Rule 1 violated: 'solution' field must remain empty outside reveal_solution mode."

    message = hint.message or ""

    # Rule 2: No triple-backtick code blocks
    if "```" in message:
        return False, "Rule 2 violated: Do not include triple-backtick code blocks."

    # Rules 3 & 4: Inspect inline backticked snippets
    inline_snippets = re.findall(r"`([^`]+)`", message)
    normalized_code = re.sub(r"\s+", "", student_code)

    for snippet in inline_snippets:
        clean_snip = snippet.strip()
        if not clean_snip:
            continue

        if re.search(r"(?<![=!<>])=(?!=)", clean_snip):
            return False, f"Rule 3 violated: Assignment operator found in `{clean_snip}`."
        if re.search(r"\b(return|def|class|break|continue|pass|import|from)\b", clean_snip):
            return False, f"Rule 3 violated: Statement keyword found in `{clean_snip}`."
        if MUTATING_METHOD_RE.search(clean_snip):
            return False, f"Rule 3 violated: Mutating method call found in `{clean_snip}`."

        is_single_identifier = bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", clean_snip))
        if not is_single_identifier:
            normalized_snip = re.sub(r"\s+", "", clean_snip)
            if normalized_snip not in normalized_code:
                return (
                    False,
                    f"Rule 4 violated: `{clean_snip}` is not present in the student's code.",
                )

    # Rule 5: Unbackticked plain-text guard
    plain_text = re.sub(r"`[^`]+`", "CODE_REF", message)

    if UNBACKTICKED_ASSIGN_RE.search(plain_text):
        return False, "Rule 5 violated: Unbackticked assignment found in hint text."
    if MUTATING_METHOD_RE.search(plain_text):
        return False, "Rule 5 violated: Unbackticked mutating method call found in hint text."
    if DEF_SIGNATURE_RE.search(plain_text):
        return False, "Rule 5 violated: Unbackticked function definition found in hint text."

    for raw_line in plain_text.splitlines():
        if _is_runnable_python_line(raw_line):
            return False, f"Rule 5 violated: Runnable Python line detected: {raw_line.strip()}"

    # Rule 6: Verify any claimed citations actually came from Qdrant for this request
    return _verify_citations(hint, allowed_citations)