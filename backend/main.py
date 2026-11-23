import os
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

# Support running uvicorn either from inside backend/ or from the project root
try:
    from verifier import verify_hint, FALLBACK_MESSAGE
except ImportError:
    from backend.verifier import verify_hint, FALLBACK_MESSAGE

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


class HintRequest(BaseModel):
    code: str
    intended_logic: str
    attempts: str
    stuck_point: str


class HintResponse(BaseModel):
    hint_type: str = Field(
        description="Type of hint provided. Must be 'socratic_probe'."
    )
    message: str = Field(
        description="A Socratic question that guides the student to find their own mistake. NEVER reveal full code or line-by-line fix."
    )
    highlighted_lines: List[int] = Field(
        default=[],
        description="Line numbers in student code relevant to where the bug or logical flaw resides."
    )
    solution: str = Field(
        default="",
        description="Must always remain empty ('') for hints. Never put code fixes here."
    )


SYSTEM_INSTRUCTION = """
You are Unwind AI, a Socratic programming tutor for novice computer science students.
Your absolute goal is to guide students to identify their own logical errors without giving away code or solution snippets.

PEDAGOGICAL RULES:
1. NEVER output complete code blocks, fixes, or direct answers.
2. NEVER write corrected expressions that do not already appear in the student's code.
3. Formulate a Socratic question or conceptual probe that nudges the student to think about their stated stuck point.
4. Reference their intended logic and stuck point directly in your question.
5. Identify which line numbers in their code are relevant to the misconception.
6. Leave the 'solution' field strictly empty ("").
"""


def _call_gemini(prompt: str) -> HintResponse:
    """Calls Gemini with 503 overload fallback and validates the JSON response."""
    models_to_try = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]

    for model_name in models_to_try:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=HintResponse,
                    temperature=0.2,
                ),
            )
            return HintResponse.model_validate_json(response.text)

        except Exception as e:
            error_msg = str(e)
            print(f"Warning: Model {model_name} failed. Reason: {error_msg}")
            if "503" in error_msg or "UNAVAILABLE" in error_msg:
                continue
            raise HTTPException(
                status_code=500,
                detail=f"Error generating hint from Gemini: {error_msg}"
            )

    raise HTTPException(
        status_code=503,
        detail="Unwind AI is currently experiencing high demand across all models. Please try again in a moment."
    )


@app.get("/")
def read_root():
    return {"status": "Unwind AI Backend is active"}


@app.post("/hint", response_model=HintResponse)
def generate_hint(request: HintRequest):
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is missing in backend/.env"
        )

    # XML tags isolate student input from instructions cleanly
    user_prompt = f"""<student_code>
{request.code}
</student_code>

THINK-FIRST GATE REFLECTION:
- Intended Logic: {request.intended_logic}
- What They Tried: {request.attempts}
- Where They Are Stuck: {request.stuck_point}

Provide a Socratic probe that helps the student notice why their code behaves differently from their intended logic."""

    # 1. Attempt 1: Generate a hint and run the 4 deterministic anti-leak rules
    first_hint = _call_gemini(user_prompt)
    is_valid, reason = verify_hint(first_hint, request.code)
    if is_valid:
        return first_hint

    print(f"Verifier rejected Attempt 1: {reason}")

    # 2. Attempt 2: Retry once, telling Gemini the exact rule it violated
    retry_prompt = (
        f"{user_prompt}\n\n"
        f"IMPORTANT CORRECTION: Your previous hint was rejected because: {reason}\n"
        f"Regenerate a purely conceptual Socratic question without violating that rule."
    )
    second_hint = _call_gemini(retry_prompt)
    is_valid_retry, retry_reason = verify_hint(second_hint, request.code)
    if is_valid_retry:
        return second_hint

    print(f"Verifier rejected Attempt 2: {retry_reason}. Returning safe fallback.")

    # 3. Deterministic fallback: guarantees 0% leak rate if both LLM attempts fail
    return HintResponse(
        hint_type="socratic_probe",
        message=FALLBACK_MESSAGE,
        highlighted_lines=[],
        solution="",
    )