import os
import time
from typing import Dict, List
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types

# Support running uvicorn either from inside backend/ or from the project root
try:
    from schemas import GeminiHintOutput, HintRequest, HintResponse
    from verifier import FALLBACK_MESSAGE, verify_hint
except ImportError:
    from backend.schemas import GeminiHintOutput, HintRequest, HintResponse
    from backend.verifier import FALLBACK_MESSAGE, verify_hint

# Load environment variables from backend/.env
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("Warning: GEMINI_API_KEY not found in environment variables!")

client = genai.Client(api_key=api_key)

app = FastAPI(title="Unwind AI Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Step 4 Hint State Machine Configuration ---
SOLUTION_UNLOCK_ROUND = 3

# Temporary in-memory round tracker: {session_id: completed_hint_rounds}.
# Resets if the server restarts; Step 6 moves this into SQLite.
session_rounds: Dict[str, int] = {}

FAST_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
SOLUTION_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]

EXPLAIN_FALLBACK_MESSAGE = (
    "Start by tracing what enters your function or loop, what changes on each step, "
    "and what comes out at the end. Which part of your code feels least clear right now?"
)

HINT_SYSTEM_INSTRUCTION = """
You are Unwind AI, a Socratic programming tutor for novice Python students.
Guide students to discover their own errors without giving away code or fixes.

STRICT ANTI-LEAK RULES (violating any rule rejects your output):
1. NEVER write triple-backtick code blocks or complete fixes.
2. NEVER write runnable Python lines, assignments, function definitions, return statements, or mutating calls (.append, .pop, .sort, etc.).
3. Even in plain English, write "when i is 0" instead of "when i = 0" so it is not flagged as an assignment.
4. Any inline backticked expression longer than a single identifier MUST appear verbatim in the student's code. Single variable/built-in names like `i` or `enumerate` are fine.
5. Keep the 'solution' field strictly empty ("").
6. Match the exact 'hint_type' requested in the prompt.
"""

REVEAL_SYSTEM_INSTRUCTION = """
You are Unwind AI. The student completed at least 3 rounds of guided hints and explicitly asked to see the solution.
1. Set 'hint_type' to 'solution'.
2. Put a brief plain-English explanation of the bug and why the fix works in 'message'.
3. Put the complete corrected Python code in 'solution'.
4. List the 1-based line numbers from the original student code that changed in 'highlighted_lines'.
"""


def _number_lines(code: str) -> str:
    """Prefixes each line with its 1-based line number so Gemini counts accurately."""
    return "\n".join(
        f"{idx}: {line}" for idx, line in enumerate(code.splitlines(), start=1)
    )


def _hint_type_for_round(round_num: int) -> str:
    if round_num == 1:
        return "socratic_probe"
    if round_num == 2:
        return "line_annotation"
    return "pseudocode_scaffold"


def _round_instructions(round_num: int, hint_type: str) -> str:
    if hint_type == "socratic_probe":
        return (
            "ROUND 1 — Set hint_type='socratic_probe'. "
            "Ask ONE sharp, tailored Socratic question based on the student's code, error/output, and question. "
            "Leave highlighted_lines as [] (we reveal line highlights in Round 2)."
        )
    if hint_type == "line_annotation":
        return (
            "ROUND 2 — Set hint_type='line_annotation'. "
            "Populate highlighted_lines with the 1-based line number(s) where the bug likely lives, "
            "and ask a narrower question pointing them to check those exact lines without stating the fix."
        )
    return (
        f"ROUND {round_num} — Set hint_type='pseudocode_scaffold'. "
        "Give a 2-to-4 step plain-English numbered outline (no trailing colons, no Python syntax, no runnable code) "
        "and highlight the relevant lines in highlighted_lines."
    )


def _sanitize_lines(lines: List[int], code: str, allow_highlights: bool) -> List[int]:
    """Keeps only unique 1-based line numbers that actually exist in the student's code."""
    if not allow_highlights:
        return []
    total_lines = len(code.splitlines())
    return list(dict.fromkeys(ln for ln in lines if 1 <= ln <= total_lines))


def _call_gemini(
    prompt: str,
    system_instruction: str,
    models_to_try: List[str],
) -> GeminiHintOutput:
    """Calls Gemini with overload/rate-limit fallback, timing logs, and Pydantic validation."""
    for model_name in models_to_try:
        start = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_schema=GeminiHintOutput,
                ),
            )
            elapsed = time.perf_counter() - start
            if not response.text:
                raise ValueError("Gemini returned an empty response.")
            parsed = GeminiHintOutput.model_validate_json(response.text)
            print(f"[Gemini] {model_name} succeeded in {elapsed:.2f}s")
            return parsed

        except Exception as e:
            elapsed = time.perf_counter() - start
            error_msg = str(e)
            print(f"[Gemini] {model_name} failed in {elapsed:.2f}s: {error_msg}")
            if any(
                code in error_msg
                for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "504", "DEADLINE_EXCEEDED")
            ):
                continue
            raise HTTPException(
                status_code=500,
                detail=f"Error generating response from {model_name}: {error_msg}",
            )

    raise HTTPException(
        status_code=503,
        detail="Unwind AI is currently experiencing high demand across all models. Please try again in a moment.",
    )


def _build_base_prompt(request: HintRequest) -> str:
    """Wraps untrusted student inputs in XML tags to separate data from instructions."""
    error_block = request.error_output.strip() or "None provided"
    return f"""<student_code_with_line_numbers>
{_number_lines(request.code)}
</student_code_with_line_numbers>

<error_or_wrong_output>
{error_block}
</error_or_wrong_output>

<student_question>
{request.user_prompt}
</student_question>"""


@app.get("/")
def read_root():
    return {"status": "Unwind AI Backend is active"}


@app.delete("/session/{session_id}")
def reset_session(session_id: str):
    """Clears round count when a student clicks Solved and starts fresh."""
    session_rounds.pop(session_id, None)
    return {"session_id": session_id, "round_number": 0, "solution_unlocked": False}


@app.post("/hint", response_model=HintResponse)
def generate_hint(request: HintRequest):
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is missing in backend/.env",
        )

    current_rounds = session_rounds.get(request.session_id, 0)
    base_prompt = _build_base_prompt(request)

    # --- BRANCH A: Unlocked Solution Reveal ---
    if request.mode == "reveal_solution":
        if current_rounds < SOLUTION_UNLOCK_ROUND:
            remaining = SOLUTION_UNLOCK_ROUND - current_rounds
            raise HTTPException(
                status_code=403,
                detail=f"Solution is locked. Complete {remaining} more hint round(s) first.",
            )

        prompt = f"{base_prompt}\n\nProvide the corrected solution and a concise explanation."
        for attempt in range(2):
            candidate = _call_gemini(prompt, REVEAL_SYSTEM_INSTRUCTION, SOLUTION_MODELS)
            is_valid, reason = verify_hint(
                candidate, request.code, mode="reveal_solution", solution_unlocked=True
            )
            if is_valid:
                return HintResponse(
                    hint_type=candidate.hint_type,
                    message=candidate.message,
                    highlighted_lines=_sanitize_lines(candidate.highlighted_lines, request.code, True),
                    solution=candidate.solution,
                    round_number=current_rounds,
                    rounds_remaining_before_unlock=0,
                    solution_unlocked=True,
                    fallback_used=False,
                )
            print(f"Reveal verifier rejected attempt {attempt + 1}: {reason}")
            prompt = f"{prompt}\n\nCORRECTION: Previous output rejected because: {reason}"

        raise HTTPException(
            status_code=502,
            detail="Could not generate a valid solution right now. Please try again.",
        )

    # --- BRANCH B: Explain / Improve (no error) — does NOT advance hint rounds ---
    if request.mode == "explain":
        expected_type = "explain"
        prompt = (
            f"{base_prompt}\n\n"
            "Set hint_type='explain'. Explain how the student's code works or discuss conceptual improvements "
            "without writing runnable code blocks or rewriting their code. Keep solution=''."
        )
        for attempt in range(2):
            candidate = _call_gemini(prompt, HINT_SYSTEM_INSTRUCTION, FAST_MODELS)
            is_valid, reason = verify_hint(
                candidate, request.code, mode="explain", solution_unlocked=False
            )
            if is_valid:
                return HintResponse(
                    hint_type=candidate.hint_type,
                    message=candidate.message,
                    highlighted_lines=_sanitize_lines(candidate.highlighted_lines, request.code, True),
                    solution="",
                    round_number=current_rounds,
                    rounds_remaining_before_unlock=max(0, SOLUTION_UNLOCK_ROUND - current_rounds),
                    solution_unlocked=current_rounds >= SOLUTION_UNLOCK_ROUND,
                    fallback_used=False,
                )
            print(f"Explain verifier rejected attempt {attempt + 1}: {reason}")
            prompt = f"{prompt}\n\nIMPORTANT CORRECTION: Rejected because: {reason}. Regenerate without violating it."

        return HintResponse(
            hint_type=expected_type,
            message=EXPLAIN_FALLBACK_MESSAGE,
            highlighted_lines=[],
            solution="",
            round_number=current_rounds,
            rounds_remaining_before_unlock=max(0, SOLUTION_UNLOCK_ROUND - current_rounds),
            solution_unlocked=current_rounds >= SOLUTION_UNLOCK_ROUND,
            fallback_used=True,
        )

    # --- BRANCH C: Progressive 3-Level Hint Ladder ---
    next_round = current_rounds + 1
    expected_type = _hint_type_for_round(next_round)
    prompt = f"{base_prompt}\n\n{_round_instructions(next_round, expected_type)}"

    for attempt in range(2):
        candidate = _call_gemini(prompt, HINT_SYSTEM_INSTRUCTION, FAST_MODELS)
        is_valid, reason = verify_hint(
            candidate, request.code, mode="hint", solution_unlocked=False
        )
        # Keep routing policy in main.py so verifier.py stays purely anti-leak
        if is_valid and candidate.hint_type != expected_type:
            is_valid = False
            reason = f"Expected hint_type='{expected_type}', got '{candidate.hint_type}'."

        if is_valid:
            session_rounds[request.session_id] = next_round
            return HintResponse(
                hint_type=candidate.hint_type,
                message=candidate.message,
                highlighted_lines=_sanitize_lines(
                    candidate.highlighted_lines,
                    request.code,
                    allow_highlights=(expected_type != "socratic_probe"),
                ),
                solution="",
                round_number=next_round,
                rounds_remaining_before_unlock=max(0, SOLUTION_UNLOCK_ROUND - next_round),
                solution_unlocked=next_round >= SOLUTION_UNLOCK_ROUND,
                fallback_used=False,
            )

        print(f"Hint verifier rejected attempt {attempt + 1} (round {next_round}): {reason}")
        prompt = (
            f"{prompt}\n\n"
            f"IMPORTANT CORRECTION: Your previous hint was rejected because: {reason}\n"
            f"Regenerate with hint_type='{expected_type}' without violating that rule."
        )

    # Both LLM attempts failed verification — advance round safely and return deterministic probe
    print(f"Returning safe fallback for round {next_round}.")
    session_rounds[request.session_id] = next_round
    return HintResponse(
        hint_type=expected_type,
        message=FALLBACK_MESSAGE,
        highlighted_lines=[],
        solution="",
        round_number=next_round,
        rounds_remaining_before_unlock=max(0, SOLUTION_UNLOCK_ROUND - next_round),
        solution_unlocked=next_round >= SOLUTION_UNLOCK_ROUND,
        fallback_used=True,
    )