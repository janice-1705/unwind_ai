"use client";
import CodeEditor from "../components/CodeEditor";
import { useState } from "react";

export default function Home() {
  const [chatInput, setChatInput] = useState("");
  const [messages, setMessages] = useState([
    { role: "ai", text: "Hello! Paste your code or describe what you're working on. I'll use Socratic hints to guide you without giving away direct answers." }
  ]);
  const [isTyping, setIsTyping] = useState(false);
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState("# Paste your code here to begin\nprint('Hello, Unwind AI!')");
  const [output, setOutput] = useState("Terminal output will appear here...");
  const [isExecuting, setIsExecuting] = useState(false);

  // Function to execute code via FastAPI backend
  const runCode = async () => {
    setIsExecuting(true);
    setOutput("Executing...");

    try {
      const response = await fetch("http://127.0.0.1:8000/api/execute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          language: language,
          code: code,
        }),
      });

      const data = await response.json();
      setOutput(data.output || "Execution failed.");
      
    } catch (error) {
      setOutput("Error connecting to backend execution engine. Is FastAPI running?");
    } finally {
      setIsExecuting(false);
    }
  };

  const handleAsk = async () => {
  if (!chatInput.trim()) return;

  // Add user message to UI immediately
  const userMsg = { role: "user", text: chatInput };
  setMessages(prev => [...prev, userMsg]);
  setChatInput("");
  setIsTyping(true);

  try {
    const response = await fetch("http://127.0.0.1:8000/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        thread_id: "session-1",
        prompt: userMsg.text,
        code_context: code, // Grabs the active code from Monaco
      }),
    });

    const data = await response.json();
    
    // Add AI response to UI
    setMessages(prev => [...prev, { role: "ai", text: data.response_text }]);
  } catch (error) {
    setMessages(prev => [...prev, { role: "ai", text: "Sorry, I couldn't connect to the backend." }]);
  } finally {
    setIsTyping(false);
  }
};

  return (
    <main className="flex h-screen w-screen bg-slate-950 text-slate-100 overflow-hidden">
      
      {/* Left Panel: Code Workspace & Terminal */}
      <section className="w-1/2 flex flex-col border-r border-slate-800">
        
        {/* Workspace Header */}
        <div className="h-12 border-b border-slate-800 flex items-center justify-between px-4 bg-slate-900">
          <div className="flex items-center gap-3">
            <span className="font-semibold">Workspace</span>
            <select 
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="bg-slate-950 border border-slate-700 text-sm rounded px-2 py-1 focus:outline-none focus:border-indigo-500"
            >
              <option value="python">Python</option>
              <option value="c">C</option>
              <option value="cpp">C++</option>
              <option value="java">Java</option>
            </select>
          </div>
          <button 
            onClick={runCode}
            disabled={isExecuting}
            className="bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-800 text-white px-4 py-1.5 rounded text-sm font-medium transition flex items-center gap-2"
          >
            {isExecuting ? "Running..." : "Run Code"}
          </button>
        </div>

        {/* Code Editor Area */}
        <div className="h-2/3 p-4 bg-slate-900/50">
          <CodeEditor code={code} language={language} onChange={(val) => setCode(val || "")} />
        </div>

        {/* Terminal Output Area */}
        <div className="h-1/3 border-t border-slate-800 flex flex-col bg-black">
          <div className="h-8 border-b border-slate-800 flex items-center px-4 text-xs font-mono text-slate-400 bg-slate-900">
            Console Output
          </div>
          <div className="flex-1 p-4 overflow-y-auto font-mono text-sm text-slate-300 whitespace-pre-wrap">
            {output}
          </div>
        </div>

      </section>

      {/* Right Panel: Socratic AI Assistant Chat */}
      <section className="w-1/2 flex flex-col bg-slate-950">
        <div className="h-12 border-b border-slate-800 flex items-center px-4 font-semibold bg-slate-900">
          Unwind AI Assistant
        </div>
        
        {/* Chat History Area */}
        <div className="flex-1 p-4 overflow-y-auto space-y-4">
          {messages.map((msg, index) => (
            <div key={index} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`p-3 rounded-lg border max-w-[85%] text-sm ${
                msg.role === "user" 
                  ? "bg-indigo-600/20 border-indigo-500/30 text-indigo-100" 
                  : "bg-slate-900 border-slate-800 text-slate-300"
              }`}>
                {msg.text}
              </div>
            </div>
          ))}
          {isTyping && (
            <div className="text-xs text-slate-500 italic">Unwind AI is thinking...</div>
          )}
        </div>

        {/* Input Bar */}
        <div className="p-4 border-t border-slate-800 bg-slate-900">
          <div className="flex gap-2">
            <input 
              type="text" 
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAsk()}
              placeholder="Ask a question or describe your issue..." 
              className="flex-1 bg-slate-950 border border-slate-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-indigo-500 text-slate-100"
            />
            <button 
              onClick={handleAsk}
              disabled={isTyping}
              className="bg-indigo-600 hover:bg-indigo-700 disabled:bg-indigo-800 text-white px-4 py-2 rounded-md text-sm font-medium transition"
            >
              Ask
            </button>
          </div>
        </div>
      </section>

    </main>
  );
}