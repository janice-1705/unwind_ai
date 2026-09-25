"use client";

import Editor from '@monaco-editor/react';

// This interface tells TypeScript exactly what properties to expect
interface CodeEditorProps {
  code: string;
  language: string;
  onChange: (value: string | undefined) => void;
}

export default function CodeEditor({ code, language, onChange }: CodeEditorProps) {
  return (
    <div className="w-full h-full rounded-md overflow-hidden border border-slate-700">
      <Editor
        height="100%"
        language={language}
        value={code}
        onChange={onChange}
        theme="vs-dark"
        options={{
          minimap: { enabled: false },
          fontSize: 14,
          wordWrap: 'on',
          padding: { top: 16 },
        }}
      />
    </div>
  );
}