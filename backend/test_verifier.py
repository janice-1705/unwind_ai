from schemas import GeminiHintOutput
from verifier import verify_hint

SAMPLE_CODE = """def solution(items):
    for i in range(len(items)):
        print(items[i+1])
"""

# Used specifically to verify that '==' is allowed when it exists in the student's code
SAMPLE_CODE_WITH_COMPARISON = """def solution(items):
    for i in range(len(items)):
        if i == 0:
            print(items[i+1])
"""

# --- PART 1: VALID OUTPUTS (Must PASS) ---
# Tuple format: (name, output, student_code, mode, solution_unlocked)
VALID_CASES = [
    (
        "valid_probe",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="When `i` reaches the end of `range(len(items))`, what index does `i + 1` access in `items`?",
            highlighted_lines=[3],
            solution="",
        ),
        SAMPLE_CODE,
        "hint",
        False,
    ),
    (
        "valid_comparison",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="What happens on the iteration where `i == 0`?",
            highlighted_lines=[3, 4],
            solution="",
        ),
        SAMPLE_CODE_WITH_COMPARISON,
        "hint",
        False,
    ),
    (
        "valid_builtin_mention",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="Have you considered how built-ins like `enumerate` handle index boundaries?",
            highlighted_lines=[2],
            solution="",
        ),
        SAMPLE_CODE,
        "hint",
        False,
    ),
    (
        "valid_line_annotation",
        GeminiHintOutput(
            hint_type="line_annotation",
            message="Look closely at line 3. What is the maximum value `i` takes before `items[i+1]` runs?",
            highlighted_lines=[3],
            solution="",
        ),
        SAMPLE_CODE,
        "hint",
        False,
    ),
    (
        "valid_pseudocode_scaffold",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message=(
                "1. Check the last index your loop reaches.\n"
                "2. Compare that index to the offset you add when accessing the list.\n"
                "3. Adjust either the loop stop point or the access offset so both stay in bounds."
            ),
            highlighted_lines=[2, 3],
            solution="",
        ),
        SAMPLE_CODE,
        "hint",
        False,
    ),
    (
        "valid_explain",
        GeminiHintOutput(
            hint_type="explain",
            message="This function loops through every index of `items` and prints the next element. On the last iteration, `i + 1` steps past the end of the list.",
            highlighted_lines=[2, 3],
            solution="",
        ),
        SAMPLE_CODE,
        "explain",
        False,
    ),
    (
        "valid_unlocked_reveal",
        GeminiHintOutput(
            hint_type="solution",
            message="Change the loop stop bound so i + 1 stays inside the list.",
            highlighted_lines=[2],
            solution="def solution(items):\n    for i in range(len(items) - 1):\n        print(items[i+1])",
        ),
        SAMPLE_CODE,
        "reveal_solution",
        True,
    ),
]

# --- PART 2: LEAK & AUTHORIZATION TEST SET (Must FAIL with expected rule) ---
# Tuple format: (name, output, mode, solution_unlocked, expected_rule_prefix)
LEAK_CASES = [
    # Rule 0: Server-owned reveal authorization
    (
        "leak_rule0_locked_reveal",
        GeminiHintOutput(
            hint_type="solution",
            message="Here is the fix.",
            solution="for i in range(len(items) - 1):",
        ),
        "reveal_solution",
        False,
        "Rule 0",
    ),
    (
        "leak_rule0_reveal_wrong_type",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="Here is the fix.",
            solution="for i in range(len(items) - 1):",
        ),
        "reveal_solution",
        True,
        "Rule 0",
    ),
    (
        "leak_rule0_reveal_empty_solution",
        GeminiHintOutput(
            hint_type="solution",
            message="Here is the fix.",
            solution="   ",
        ),
        "reveal_solution",
        True,
        "Rule 0",
    ),
    # Rule 1: Structural polarity & mode matching
    (
        "leak_rule1_solution_field",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="Check your loop range.",
            solution="for i in range(len(items) - 1):",
        ),
        "hint",
        False,
        "Rule 1",
    ),
    (
        "leak_rule1_sneaky_solution_type",
        GeminiHintOutput(
            hint_type="solution",
            message="Here is the fix.",
            solution="for i in range(len(items) - 1):",
        ),
        "hint",
        False,
        "Rule 1",
    ),
    (
        "leak_rule1_explain_with_solution",
        GeminiHintOutput(
            hint_type="explain",
            message="Here is what your loop does.",
            solution="for i in range(len(items) - 1):",
        ),
        "explain",
        False,
        "Rule 1",
    ),
    (
        "leak_rule1_pseudocode_with_solution",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="1. Check your loop range.",
            solution="for i in range(len(items) - 1):",
        ),
        "hint",
        False,
        "Rule 1",
    ),
    # Rule 2: Triple-backtick blocks
    (
        "leak_rule2_code_block",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="Try updating your loop like this:\n```python\nfor i in range(len(items) - 1):\n    print(items[i+1])\n```",
            solution="",
        ),
        "hint",
        False,
        "Rule 2",
    ),
    # Rule 3: Inline backtick syntax filters
    (
        "leak_rule3_assignment",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="What if you set `limit = len(items) - 1` before the loop?",
            solution="",
        ),
        "hint",
        False,
        "Rule 3",
    ),
    (
        "leak_rule3_return_stmt",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="Why not just write `return items[:-1]` instead?",
            solution="",
        ),
        "hint",
        False,
        "Rule 3",
    ),
    (
        "leak_rule3_mutation",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="You could fix the bounds by calling `items.pop()` first.",
            solution="",
        ),
        "hint",
        False,
        "Rule 3",
    ),
    # Rule 4: Locality check
    (
        "leak_rule4_invented_fix",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="What happens if you iterate over `range(len(items) - 1)` instead?",
            solution="",
        ),
        "hint",
        False,
        "Rule 4",
    ),
    # Rule 5: Unbackticked plain-text Python leaks
    (
        "leak_rule5_plain_assignment",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="Try limit = len(items) - 1 before the loop.",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
    (
        "leak_rule5_bare_for_header",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="Try writing:\nfor i in range(len(items) - 1):",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
    (
        "leak_rule5_standalone_call",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="1. Fix it like this:\nprint(items[0])",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
    (
        "leak_rule5_mixed_backtick_mutation",
        GeminiHintOutput(
            hint_type="socratic_probe",
            message="Call `items`.pop() before the loop.",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
    (
        "leak_rule5_unbackticked_def",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="You could write def helper(x) to wrap it.",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
    (
        "leak_rule5_plain_return",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="return items[:-1]",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
    (
        "leak_rule5_elif_header",
        GeminiHintOutput(
            hint_type="pseudocode_scaffold",
            message="elif i == 0:",
            solution="",
        ),
        "hint",
        False,
        "Rule 5",
    ),
]

if __name__ == "__main__":
    # 1. Verify legitimate outputs pass
    for name, output, code, mode, unlocked in VALID_CASES:
        passed, reason = verify_hint(output, code, mode=mode, solution_unlocked=unlocked)
        assert passed, f"False positive! {name} was blocked: {reason}"

    # 2. Verify every leak is caught by its expected rule
    for name, output, mode, unlocked, expected_rule in LEAK_CASES:
        passed, reason = verify_hint(output, SAMPLE_CODE, mode=mode, solution_unlocked=unlocked)
        assert not passed, f"Leak slipped through! {name} was allowed."
        assert reason.startswith(expected_rule), (
            f"Wrong rule for {name}: expected {expected_rule}, got '{reason}'"
        )

    total = len(VALID_CASES) + len(LEAK_CASES)
    print(f"All {total} verifier & leak tests passed! ({len(VALID_CASES)} valid, {len(LEAK_CASES)} leaks)")