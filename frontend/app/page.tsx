"use client";
import CodeEditor from "../components/CodeEditor";
import { useState } from "react";

export default function Home() {
  const [language, setLanguage] = useState("python");
  const [code, setCode] = useState("# Paste your code here to begin\nprint('Hello, Unwind AI!')");
  const [output, setOutput] = useState("Terminal output will appear here...");
  const [isExecuting, setIsExecuting] = useState(false);

  // Function to execute code using the free Piston API
  const runCode = async () => {
    setIsExecuting(true);
    setOutput("Executing...");
    
    // Map our language selection to Piston's runtime versions
    const languageVersions: Record<string, string> = {
      python: "3.10.0",
      c: "10.2.0",
      cpp: "10.2.0",
      java: "15.0.2"
    };

    try {
      const response = await fetch("https://emkc.org/api/v2/piston/execute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          language: language,
          version: languageVersions[language],
          files: [{ content: code }],
        }),
      });

      const data = await response.json();
      
      if (data.run && data.run.output) {
        setOutput(data.run.output);
      } else if (data.compile && data.compile.output) {
        setOutput(data.compile.output); // Show compilation errors for C/C++/Java
      } else {
        setOutput(data.message || "Execution failed.");
      }
    } catch (error) {
      setOutput("Error connecting to execution engine.");
    } finally {
      setIsExecuting(false);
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
          <div className="bg-slate-900 p-3 rounded-lg border border-slate-800 max-w-[85%]">
            <p className="text-sm text-slate-300">
              Hello! Paste your code or describe what you're working on. I'll use Socratic hints to guide you without giving away direct answers[cite: 4].
            </p>
          </div>
        </div>

        {/* Input Bar */}
        <div className="p-4 border-t border-slate-800 bg-slate-900">
          <div className="flex gap-2">
            <input 
              type="text" 
              placeholder="Ask a question or describe your issue..." 
              className="flex-1 bg-slate-950 border border-slate-700 rounded-md px-3 py-2 text-sm focus:outline-none focus:border-indigo-500 text-slate-100"
            />
            <button className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-md text-sm font-medium transition">
              Ask
            </button>
          </div>
        </div>
      </section>

    </main>
  );
}