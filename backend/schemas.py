from typing import Literal
from pydantic import BaseModel, Field

# Controls which branch of the updated flowchart the request enters.
RequestMode = Literal["hint", "reveal_solution", "explain"]

# Bounded set of tutor moves (becomes a JSON Schema enum for Gemini).
HintType = Literal[
    "socratic_probe",       # Round 1
    "line_annotation",      # Round 2
    "pseudocode_scaffold",  # Round 3+
    "solution",             # Only valid when mode == "reveal_solution" & unlocked
    "explain",              # Right branch: no error / code understanding
]


class HintRequest(BaseModel):
    """Sent from Next.js to FastAPI /hint (single-box Think-First Gate)."""
    session_id: str = Field(min_length=1, description="Identifies the current coding session.")
    code: str = Field(min_length=1, description="Current Python code from Monaco.")
    # Optional until Pyodide auto-populates stderr / stdout after Step 4.
    error_output: str = Field(default="", description="Error traceback or wrong output, if any.")
    # Replaces the old 3-field questionnaire (intended_logic, attempts, stuck_point).
    user_prompt: str = Field(
        min_length=5,
        description="Single box: what went wrong, or what the user wants help with.",
    )
    mode: RequestMode = "hint"
    # Optional 1-based cursor line from Monaco; used to slice a local window for RAG.
    # ge=1 is safe here because HintRequest is FastAPI input only, not sent to Gemini.
    cursor_line: int | None = Field(
        default=None,
        ge=1,
        description="1-based cursor line in Monaco, if available.",
    )
    # Intentionally NO rounds_completed or solution_unlocked here — server-side only.


class GeminiHintOutput(BaseModel):
    """Exact JSON schema passed to Gemini structured outputs (keep flat, no min/max)."""
    hint_type: HintType
    message: str = Field(description="Tutor guidance, tailored Socratic question, or explanation.")
    highlighted_lines: list[int] = Field(
        default_factory=list,
        description="1-based line numbers in the student's code to highlight in Monaco.",
    )
    # Must be empty string "" for all hint modes; populated only for reveal_solution.
    solution: str = Field(
        default="",
        description="Empty string unless mode is reveal_solution after 3 completed rounds.",
    )
    # Flat list[str] with no min/max so it stays safe for Gemini structured outputs.
    citations: list[str] = Field(
        default_factory=list,
        description=(
            "Exact CITATION_ID strings from <reference_docs> used to ground this response "
            "(no brackets). Return [] if <reference_docs> is NONE."
        ),
    )


class HintResponse(GeminiHintOutput):
    """Returned to Next.js: Gemini output (including citations) plus server-owned state fields."""
    round_number: int
    rounds_remaining_before_unlock: int
    solution_unlocked: bool
    fallback_used: bool = False  # Logged later in Step 7/8 evaluation
    # Server-owned: True only when at least one verified citation is present.
    rag_grounded: bool = False