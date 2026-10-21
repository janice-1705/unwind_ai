// app/workspace/page.tsx
'use client';

import { useState } from 'react';
import Editor from '@monaco-editor/react';
import { LogOut, Settings, UserCircle, Send, Sparkles } from 'lucide-react';

interface HintResult {
  hint_type: string;
  message: string;
  highlighted_lines: number[];
}

export default function Workspace() {
  // Monaco Editor Code state
  const [code, setCode] = useState<string>(
    "# Write your Python code here\ndef solution(items):\n    for i in range(len(items)):\n        print(items[i+1]) # Potential out-of-bounds error"
  );

  // Think-First Gate Form states
  const [intendedLogic, setIntendedLogic] = useState('');
  const [attempts, setAttempts] = useState('');
  const [stuckPoint, setStuckPoint] = useState('');

  // Response state
  const [loading, setLoading] = useState(false);
  const [hint, setHint] = useState<HintResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Submit handler for Think-First Gate
  const handleRequestHint = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!intendedLogic || !stuckPoint) {
      alert("Please fill in what you are trying to do and where you are stuck!");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await fetch('http://127.0.0.1:8000/hint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code,
          intended_logic: intendedLogic,
          attempts: attempts || 'None specified',
          stuck_point: stuckPoint,
        }),
      });

      if (!res.ok) {
        throw new Error(`Server error: ${res.status}`);
      }

      const data: HintResult = await res.json();
      setHint(data);
    } catch (err: any) {
      setError(err.message || 'Failed to fetch hint from Unwind AI');
    } finally {
      setLoading(false);
    }
  };

  return (
    // Main container matching beige background
    <div className="flex flex-col h-screen w-full bg-[#F4EAE0] p-4 font-sans overflow-hidden">
      
      {/* Header Row */}
      <header className="flex justify-between items-center mb-4 px-2">
        {/* Logo area using actual /logo.png */}
        <div className="flex items-center gap-2">
          <img 
            src="/logo.png" 
            alt="Unwind AI" 
            className="h-14 w-auto object-contain"
          />
        </div>

        {/* Center title */}
        <div className="text-xl text-slate-800 font-medium">
          Session: Python Loops & Indexing
        </div>

        {/* Right controls */}
        <div className="flex items-center gap-4 text-slate-800">
          <span className="text-lg font-medium mr-2">Hint: 1/4</span>
          <button className="hover:text-slate-600 transition-colors"><LogOut size={24} /></button>
          <button className="hover:text-slate-600 transition-colors"><Settings size={24} /></button>
          <button className="hover:text-slate-600 transition-colors"><UserCircle size={28} /></button>
        </div>
      </header>

      {/* Main Workspace Area */}
      <div className="flex flex-1 gap-4 overflow-hidden">
        
        {/* Left Column (Editor & Console) */}
        <div className="flex flex-col flex-1 gap-4">
          
          {/* Monaco Editor Container */}
          <div className="flex-1 bg-white rounded-3xl overflow-hidden shadow-sm flex flex-col p-4 relative">
             <div className="flex-1 rounded-xl overflow-hidden relative">
               <Editor
                  height="100%"
                  defaultLanguage="python"
                  value={code}
                  onChange={(val) => setCode(val || '')}
                  theme="light"
                  options={{
                    minimap: { enabled: false },
                    fontSize: 14,
                    padding: { top: 16 },
                    scrollBeyondLastLine: false,
                  }}
                />
            </div>
          </div>

          {/* Output/Console Container */}
          <div className="h-44 bg-[#CFD5DC] rounded-3xl shadow-sm p-6 flex flex-col justify-between">
            <span className="text-slate-700 font-semibold text-sm">Console Output</span>
            <div className="font-mono text-xs text-slate-600 bg-slate-200/50 p-3 rounded-xl">
              Ready to run...
            </div>
          </div>
        </div>

        {/* Right Column (Tutor Panel / Think-First Gate) */}
        <div className="w-[380px] lg:w-[420px] bg-[#162736] rounded-3xl shadow-sm flex flex-col p-6 text-white overflow-y-auto">
          
          <div className="flex items-center gap-2 mb-4 pb-3 border-b border-slate-700">
            <Sparkles className="text-[#7BB899]" size={20} />
            <h2 className="text-lg font-semibold tracking-wide">Think-First Gate</h2>
          </div>

          {/* Display Hint if Generated */}
          {hint && (
            <div className="mb-6 p-4 bg-[#23384A] border border-[#7BB899]/40 rounded-2xl animate-fade-in">
              <span className="text-xs font-semibold text-[#7BB899] uppercase tracking-wider block mb-1">
                Socratic Probe
              </span>
              <p className="text-sm text-slate-200 leading-relaxed mb-3">
                {hint.message}
              </p>
              {hint.highlighted_lines.length > 0 && (
                <p className="text-xs text-slate-400">
                  Focus area: Line(s) {hint.highlighted_lines.join(', ')}
                </p>
              )}
            </div>
          )}

          {error && (
            <div className="mb-4 p-3 bg-red-500/20 border border-red-500/40 text-red-200 text-xs rounded-xl">
              {error}
            </div>
          )}

          {/* Think-First Form */}
          <form onSubmit={handleRequestHint} className="flex-1 flex flex-col gap-4 text-xs">
            <div>
              <label className="block text-slate-300 font-medium mb-1">
                1. What is your intended logic? *
              </label>
              <textarea
                value={intendedLogic}
                onChange={(e) => setIntendedLogic(e.target.value)}
                placeholder="e.g., I want to loop through the list and print each element."
                className="w-full h-16 bg-[#23384A] text-slate-100 rounded-xl p-3 border border-slate-700 focus:outline-none focus:border-[#7BB899] resize-none"
                required
              />
            </div>

            <div>
              <label className="block text-slate-300 font-medium mb-1">
                2. What have you tried so far?
              </label>
              <textarea
                value={attempts}
                onChange={(e) => setAttempts(e.target.value)}
                placeholder="e.g., I added 1 to index i inside the print statement."
                className="w-full h-16 bg-[#23384A] text-slate-100 rounded-xl p-3 border border-slate-700 focus:outline-none focus:border-[#7BB899] resize-none"
              />
            </div>

            <div>
              <label className="block text-slate-300 font-medium mb-1">
                3. Where are you stuck? *
              </label>
              <textarea
                value={stuckPoint}
                onChange={(e) => setStuckPoint(e.target.value)}
                placeholder="e.g., It gives an IndexError: list index out of range."
                className="w-full h-16 bg-[#23384A] text-slate-100 rounded-xl p-3 border border-slate-700 focus:outline-none focus:border-[#7BB899] resize-none"
                required
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="mt-auto w-full py-3 bg-[#7BB899] hover:bg-[#6BA888] text-[#102231] font-semibold rounded-full transition-colors flex items-center justify-center gap-2 text-sm disabled:opacity-50"
            >
              {loading ? (
                <span>Generating Socratic Hint...</span>
              ) : (
                <>
                  <span>Ask Unwind AI</span>
                  <Send size={16} />
                </>
              )}
            </button>
          </form>

        </div>

      </div>
    </div>
  );
}