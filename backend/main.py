# backend/main.py
import os
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

# Load environment variables from backend/.env
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("Warning: GEMINI_API_KEY not found in environment variables!")

# Initialize Google GenAI client
client = genai.Client(api_key=api_key)

app = FastAPI(title="Unwind AI Backend")

# Enable CORS for Next.js frontend (running on port 3000 or 3001)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request Payload Schema from Frontend Think-First Gate
class HintRequest(BaseModel):
    code: str
    intended_logic: str
    attempts: str
    stuck_point: str

# Pydantic Output Schema for Gemini Structured Output
class HintResponse(BaseModel):
    hint_type: str = Field(
        description="Type of hint provided. For Step 2, must be 'socratic_probe'."
    )
    message: str = Field(
        description="A Socratic question that guides the student to find their own mistake. NEVER reveal full code or line-by-line fix."
    )
    highlighted_lines: List[int] = Field(
        default=[],
        description="Line numbers in student code relevant to where the bug or logical flaw resides."
    )

SYSTEM_INSTRUCTION = """
You are Unwind AI, a Socratic programming tutor for novice computer science students.
Your absolute goal is to guide students to identify their own logical errors without giving away code or solution snippets.

PEDAGOGICAL RULES:
1. NEVER output complete code blocks, fixes, or direct answers.
2. Formulate a Socratic question or conceptual probe that nudges the student to think about their stated stuck point.
3. Reference their intended logic and stuck point directly in your question.
4. Identify which line numbers in their code are relevant to the misconception.
"""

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

    user_prompt = f"""
        STUDENT CODE:
        ```python
        {request.code}
        THINK-FIRST GATE REFLECTION:

        Intended Logic: {request.intended_logic}

        What They Tried: {request.attempts}

        Where They Are Stuck: {request.stuck_point}

        Provide a Socratic probe that helps the student notice why their code behaves differently from their intended logic.
        """
    # List of models to try in order of preference
    models_to_try = ['gemini-3.8-flash', 'gemini-3.6-flash', 'gemini-3.5-flash-lite']

    for model_name in models_to_try:
        try:
            # Call Gemini using structured output schema
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=HintResponse,
                    temperature=0.2, 
                ),
            )

            # Parse JSON response into the Pydantic model
            structured_hint = HintResponse.model_validate_json(response.text)
            return structured_hint

        except Exception as e:
            error_msg = str(e)
            print(f"Warning: Model {model_name} failed. Reason: {error_msg}")
            
            # If the error is an overload (503), continue the loop to try the next model
            if "503" in error_msg or "UNAVAILABLE" in error_msg:
                continue
                
            # If it's a different error (like a bad API key or 404), fail immediately
            raise HTTPException(
                status_code=500, 
                detail=f"Error generating hint from Gemini: {error_msg}"
            )
            
    # If the loop finishes without returning, all models in the list failed with 503s
    raise HTTPException(
        status_code=503, 
        detail="Unwind AI is currently experiencing high demand across all models. Please try again in a moment."
    )