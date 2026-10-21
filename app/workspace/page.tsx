// app/workspace/page.tsx

'use client'; // Monaco requires browser APIs, so this must be a Client Component

import Editor from '@monaco-editor/react';
import { LogOut, Settings, UserCircle } from 'lucide-react';

export default function Workspace() {
  return (
    // Main container matching beige design background
    <div className="flex flex-col h-screen w-full bg-[#F4EAE0] p-4 font-sans overflow-hidden">
      
      {/* Header Row */}
      <header className="flex justify-between items-center mb-4 px-2">
        <div className="flex items-center gap-2">
          <div className="font-bold text-2xl text-slate-800 tracking-tight flex items-center">
            <span className="text-[#3E7B68] mr-1">🔗</span> Unwind AI
          </div>
        </div>

        <div className="text-xl text-slate-800 font-medium">
          Session: Python Loops & Logic
        </div>

        <div className="flex items-center gap-4 text-slate-800">
          <span className="text-lg font-medium mr-2">Hint: 2/4</span>
          <button className="hover:text-slate-600 transition-colors"><LogOut size={24} /></button>
          <button className="hover:text-slate-600 transition-colors"><Settings size={24} /></button>
          <button className="hover:text-slate-600 transition-colors"><UserCircle size={28} /></button>
        </div>
      </header>

      {/* Main Content Split Screen */}
      <div className="flex flex-1 gap-4 overflow-hidden">
        
        {/* Left Column: Monaco Editor + Output Console */}
        <div className="flex flex-col flex-1 gap-4">
          
          {/* Editor Container */}
          <div className="flex-1 bg-white rounded-3xl overflow-hidden shadow-sm flex flex-col p-4 relative">
             <div className="flex-1 rounded-xl overflow-hidden relative">
               <Editor
                  height="100%"
                  defaultLanguage="python"
                  defaultValue="# 1. What is your intended logic?\n# 2. What have you tried?\n# 3. Where are you stuck?\n\ndef solution():\n    pass"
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

          {/* Console Output Box */}
          <div className="h-48 bg-[#CFD5DC] rounded-3xl shadow-sm p-6 flex items-center justify-center">
            <span className="text-slate-700 font-medium">Output / Console</span>
          </div>
        </div>

        {/* Right Column: Tutor Panel */}
        <div className="w-[350px] lg:w-[400px] bg-[#162736] rounded-3xl shadow-sm flex flex-col p-6">
          <div className="flex-1 flex items-start justify-center text-slate-300 mt-4 font-medium">
            Tutor Panel (Hints & Guidance)
          </div>
          
          {/* Chat Input Placeholder */}
          <div className="mt-4">
            <div className="h-10 bg-[#CFD5DC] rounded-full w-full opacity-80 cursor-text flex items-center px-4 text-slate-600 text-sm">
              Type your response...
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}