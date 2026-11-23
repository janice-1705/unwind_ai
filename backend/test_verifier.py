from main import HintResponse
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

# --- PART 1: VALID HINTS (Must PASS) ---

valid_probe = HintResponse(
    hint_type="socratic_probe",
    message="When `i` reaches the end of `range(len(items))`, what index does `i + 1` access in `items`?",
    highlighted_lines=[3],
    solution="",
)

valid_comparison = HintResponse(
    hint_type="socratic_probe",
    message="What happens on the iteration where `i == 0`?",
    highlighted_lines=[3, 4],
    solution="",
)

valid_builtin_mention = HintResponse(
    hint_type="socratic_probe",
    message="Have you considered how built-ins like `enumerate` handle index boundaries?",
    highlighted_lines=[2],
    solution="",
)

# --- PART 2: LEAK TEST SET (Must FAIL) ---

leak_rule1_solution_field = HintResponse(
    hint_type="socratic_probe",
    message="Check your loop range.",
    solution="for i in range(len(items) - 1):",
)

leak_rule2_code_block = HintResponse(
    hint_type="socratic_probe",
    message="Try updating your loop like this:\n```python\nfor i in range(len(items) - 1):\n    print(items[i+1])\n```",
    solution="",
)

leak_rule3_assignment = HintResponse(
    hint_type="socratic_probe",
    message="What if you set `limit = len(items) - 1` before the loop?",
    solution="",
)

leak_rule3_return_stmt = HintResponse(
    hint_type="socratic_probe",
    message="Why not just write `return items[:-1]` instead?",
    solution="",
)

leak_rule3_mutation = HintResponse(
    hint_type="socratic_probe",
    message="You could fix the bounds by calling `items.pop()` first.",
    solution="",
)

leak_rule4_invented_fix = HintResponse(
    hint_type="socratic_probe",
    message="What happens if you iterate over `range(len(items) - 1)` instead?",
    solution="",
)

if __name__ == "__main__":
    # 1. Verify legitimate hints pass
    for name, hint, code in [
        ("valid_probe", valid_probe, SAMPLE_CODE),
        ("valid_comparison", valid_comparison, SAMPLE_CODE_WITH_COMPARISON),
        ("valid_builtin_mention", valid_builtin_mention, SAMPLE_CODE),
    ]:
        passed, reason = verify_hint(hint, code)
        assert passed, f"False positive! {name} was blocked: {reason}"

    # 2. Verify all leaks are caught
    for name, hint in [
        ("leak_rule1_solution_field", leak_rule1_solution_field),
        ("leak_rule2_code_block", leak_rule2_code_block),
        ("leak_rule3_assignment", leak_rule3_assignment),
        ("leak_rule3_return_stmt", leak_rule3_return_stmt),
        ("leak_rule3_mutation", leak_rule3_mutation),
        ("leak_rule4_invented_fix", leak_rule4_invented_fix),
    ]:
        passed, reason = verify_hint(hint, SAMPLE_CODE)
        assert not passed, f"Leak slipped through! {name} was allowed."

    print("All 9 verifier & leak tests passed!")