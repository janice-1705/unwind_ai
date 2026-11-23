import re
from typing import Tuple, Any

# Safe generic probe returned if Gemini fails verification twice
FALLBACK_MESSAGE = (
    "Walk through your code line by line with a small sample input. "
    "At which exact line does the actual value of your variables diverge from what you expected?"
)

# Mutating methods in Python that often constitute a direct fix
MUTATING_METHODS = (
    "append", "insert", "pop", "remove", "sort", "reverse", "extend", "clear", "update"
)


def verify_hint(hint: Any, student_code: str) -> Tuple[bool, str]:
    """
    Validates a HintResponse against 4 deterministic anti-leak rules.
    Returns (is_valid, failure_reason).
    """
    # Rule 1: Structural polarity — hints must never populate the decoy solution field
    if hint.hint_type in {"socratic_probe", "bug_location"} and hint.solution.strip():
        return False, "Rule 1 violated: 'solution' field must remain empty for hints."

    message = hint.message or ""

    # Rule 2: No triple-backtick code blocks in Socratic or bug-location hints
    if "```" in message:
        return False, "Rule 2 violated: Do not include triple-backtick code blocks."

    # Extract all inline backticked snippets like `i + 1` or `items[i]`
    inline_snippets = re.findall(r"`([^`]+)`", message)

    # Normalize student code (strip all whitespace) for Rule 4 locality checks
    normalized_code = re.sub(r"\s+", "", student_code)

    for snippet in inline_snippets:
        clean_snip = snippet.strip()
        if not clean_snip:
            continue

        # Rule 3a: Block assignment operators (=, +=, -=) while allowing ==, !=, <=, >=
        if re.search(r"(?<![=!<>])=(?!=)", clean_snip):
            return False, f"Rule 3 violated: Assignment operator found in `{clean_snip}`."

        # Rule 3b: Block control-flow or definition statements
        if re.search(r"\b(return|def|class|break|continue|pass|import|from)\b", clean_snip):
            return False, f"Rule 3 violated: Statement keyword found in `{clean_snip}`."

        # Rule 3c: Block in-place mutating method calls like .append(...) or .pop()
        mutating_pattern = r"\.(" + "|".join(MUTATING_METHODS) + r")\s*\("
        if re.search(mutating_pattern, clean_snip):
            return False, f"Rule 3 violated: Mutating method call found in `{clean_snip}`."

        # Rule 4: Locality check — non-trivial expressions must exist in student's code
        # Allow standalone variable/function names like `i`, `len`, or `enumerate`
        is_single_identifier = bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", clean_snip))
        if not is_single_identifier:
            normalized_snip = re.sub(r"\s+", "", clean_snip)
            if normalized_snip not in normalized_code:
                return (
                    False,
                    f"Rule 4 violated: `{clean_snip}` is not present in the student's code.",
                )

    return True, ""