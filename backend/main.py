import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from dotenv import load_dotenv
import google.generativeai as genai

# Load environment variables
load_dotenv()

# Configure Gemini API
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))


app = FastAPI(title="Unwind AI Backend", version="1.0.0")

# Enable CORS for the Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    thread_id: str
    prompt: str
    code_context: Optional[str] = None
    task_description: Optional[str] = None

class ChatResponse(BaseModel):
    thread_id: str
    response_text: str
    status: str

class ExecuteRequest(BaseModel):
    language: str
    code: str

# Define the Socratic Guardrails for the AI Tutor
SOCRATIC_INSTRUCTION = """
You are Unwind AI, an expert computer science tutor. 
Your goal is to help the student perform just beyond their current independent ability by providing scaffolded guidance[cite: 8].
CRITICAL RULES:
1. NEVER provide direct code solutions or write the final code for the student[cite: 7].
2. Use Socratic questioning: ask one bounded, targeted question that prompts the learner to reconstruct the code's behavior or identify their own logical error[cite: 5].
3. If the student asks for the answer, politely decline and ask a clarifying question about their current approach[cite: 7, 8].
"""

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "unwind-ai-backend"}

@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(payload: ChatRequest):
    try:
        # Initialize the model with our pedagogical instructions
        model = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            system_instruction=SOCRATIC_INSTRUCTION
        )
        
        # Combine the user's prompt with their active code context
        full_prompt = f"Student Query: {payload.prompt}\n\nCurrent Code:\n{payload.code_context}"
        
        # Generate the Socratic response
        response = model.generate_content(full_prompt)
        
        return ChatResponse(
            thread_id=payload.thread_id, 
            response_text=response.text, 
            status="success"
        )
    except Exception as e:
        return ChatResponse(
            thread_id=payload.thread_id,
            response_text=f"Error connecting to AI: {str(e)}",
            status="error"
        )

@app.post("/api/execute")
async def execute_code(payload: ExecuteRequest):
    # Mock execution response. We will replace this with a local Docker sandbox later.
    mock_output = f">> Simulated {payload.language} execution successful.\n>> Output:\nHello, Unwind AI!\n\n(Note: Connect local execution engine to parse real code)"
    return {"output": mock_output}