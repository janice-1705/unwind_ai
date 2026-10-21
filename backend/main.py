# backend/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Unwind AI Backend")

# Enable CORS so our Next.js frontend (on port 3000/3001) can talk to FastAPI (on port 8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Define the expected JSON body for incoming hint requests
class HintRequest(BaseModel):
    code: str
    user_logic: str

@app.get("/")
def read_root():
    return {"status": "Unwind AI Backend is running"}

# Skeleton /hint endpoint returning a hardcoded Socratic probe
@app.post("/hint")
def get_hint(request: HintRequest):
    return {
        "hint_type": "socratic_probe",
        "message": "What do you expect the variable to hold on the first iteration of your loop?",
        "highlighted_lines": [4]
    }