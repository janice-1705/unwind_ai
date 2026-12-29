// app/workspace/page.tsx
'use client';

import { useEffect, useRef, useState } from 'react';
import Editor, { type OnMount } from '@monaco-editor/react';
import {
  BookOpen,
  CheckCircle2,
  Code2,
  Eye,
  Lightbulb,
  Loader2,
  LogOut,
  Play,
  Send,
  Settings,
  Sparkles,
  Square,
  UserCircle,
} from 'lucide-react';
import { runCode, stopRun, type RunnerStatus } from '../../lib/pythonRunner';

type RequestMode = 'hint' | 'reveal_solution' | 'explain';
type PanelTab = 'hint' | 'explain';
type RunOutcome = 'idle' | 'ok' | 'error' | 'timedOut' | 'stopped';

type EditorInstance = Parameters<OnMount>[0];
type MonacoInstance = Parameters<OnMount>[1];

interface HintResponse {
  hint_type: 'socratic_probe' | 'line_annotation' | 'pseudocode_scaffold' | 'solution' | 'explain';
  message: string;
  highlighted_lines: number[];
  solution: string;
  citations: string[];
  rag_grounded: boolean;
  round_number: number;
  rounds_remaining_before_unlock: number;
  solution_unlocked: boolean;
  fallback_used: boolean;
}

const API_BASE = 'http://127.0.0.1:8000';
const SOLUTION_UNLOCK_ROUND = 3;

const DEFAULT_CODE = `# Write your Python code here
def solution(items):
    for i in range(len(items)):
        print(items[i+1]) # Potential out-of-bounds error

solution([10, 20])`;

function formatBadgeLabel(item: HintResponse): string {
  switch (item.hint_type) {
    case 'socratic_probe':
      return `Round ${item.round_number} · Socratic Probe`;
    case 'line_annotation':
      return `Round ${item.round_number} · Bug Location`;
    case 'pseudocode_scaffold':
      return `Round ${item.round_number} · Pseudo-Code Scaffold`;
    case 'solution':
      return 'AI Solution';
    case 'explain':
      return 'Code Explanation';
  }
}

export default function Workspace() {
  // Generated client-side in useEffect to avoid Next.js hydration mismatches
  const [sessionId, setSessionId] = useState<string>('');

  // Editor & Pyodide Runner states
  const [code, setCode] = useState<string>(DEFAULT_CODE);
  const [stdin, setStdin] = useState<string>('');
  const [errorOutput, setErrorOutput] = useState<string>('');
  const [runnerStatus, setRunnerStatus] = useState<RunnerStatus | null>(null);
  const [runOutcome, setRunOutcome] = useState<RunOutcome>('idle');

  // Single-box Think-First Gate states
  const [panelTab, setPanelTab] = useState<PanelTab>('hint');
  const [userPrompt, setUserPrompt] = useState<string>('');

  // Server-owned session state mirrored from /hint responses
  const [roundNumber, setRoundNumber] = useState<number>(0);
  const [solutionUnlocked, setSolutionUnlocked] = useState<boolean>(false);

  // Conversation / feedback state
  const [history, setHistory] = useState<HintResponse[]>([]);
  const [loadingMode, setLoadingMode] = useState<RequestMode | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Refs for Monaco decorations, thread autoscroll, and safe unmount cleanup
  const editorRef = useRef<EditorInstance | null>(null);
  const monacoRef = useRef<MonacoInstance | null>(null);
  const decorationsRef = useRef<ReturnType<EditorInstance['createDecorationsCollection']> | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);
  const isRunningRef = useRef<boolean>(false);

  useEffect(() => {
    setSessionId(`ws-${crypto.randomUUID()}`);
  }, []);

  useEffect(() => {
    isRunningRef.current = runnerStatus !== null;
  }, [runnerStatus]);

  useEffect(() => {
    return () => {
      // Only kill the worker on unmount if code is actively executing (preserves warm cache otherwise)
      if (isRunningRef.current) {
        stopRun();
      }
    };
  }, []);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [history]);

  const handleEditorMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;
    decorationsRef.current = editor.createDecorationsCollection([]);
  };

  const applyLineHighlights = (lines: number[]) => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    const collection = decorationsRef.current;
    if (!editor || !monaco || !collection) return;

    if (lines.length === 0) {
      collection.clear();
      return;
    }

    const decorations = lines.map((line) => ({
      range: new monaco.Range(line, 1, line, 1),
      options: {
        isWholeLine: true,
        className: 'unwind-highlight-line',
        linesDecorationsClassName: 'unwind-highlight-gutter',
      },
    }));

    collection.set(decorations);
    editor.revealLineInCenter(lines[0]);
  };

  const handleRunCode = async () => {
    if (!code.trim()) {
      setErrorOutput('Add some Python code in the editor before running.');
      setRunOutcome('error');
      return;
    }

    setErrorOutput('');
    setRunOutcome('idle');
    setRunnerStatus('loading');

    try {
      const result = await runCode(code, 'python', stdin, {
        onStatus: (status) => setRunnerStatus(status),
      });

      const combined = [result.stdout, result.stderr]
        .filter((part) => part.trim().length > 0)
        .join('\n\n');

      setErrorOutput(combined);

      if (result.timedOut) {
        setRunOutcome('timedOut');
      } else if (result.stopped) {
        setRunOutcome('stopped');
      } else if (result.exitCode === 0) {
        setRunOutcome('ok');
      } else {
        setRunOutcome('error');
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to run Python code.';
      setErrorOutput(msg);
      setRunOutcome('error');
    } finally {
      setRunnerStatus(null);
    }
  };

  const handleStopCode = () => {
    stopRun();
  };

  const callTutorApi = async (mode: RequestMode) => {
    if (!sessionId) return;

    if (!code.trim()) {
      setError('Add some Python code in the editor first.');
      return;
    }

    const promptText =
      mode === 'reveal_solution'
        ? userPrompt.trim() || 'Show me the solution.'
        : userPrompt.trim();

    if (mode !== 'reveal_solution' && promptText.length < 5) {
      setError('Describe what you need help with in at least 5 characters.');
      return;
    }

    setLoadingMode(mode);
    setError(null);

    try {
      // 1-based cursor line from Monaco; stays populated even after focusing the textarea.
      // Falls back to null if the editor model isn't ready yet (FastAPI handles null cleanly).
      const cursorLine = editorRef.current?.getPosition()?.lineNumber ?? null;

      const res = await fetch(`${API_BASE}/hint`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          code,
          error_output: errorOutput,
          user_prompt: promptText,
          mode,
          cursor_line: cursorLine,
        }),
      });

      if (!res.ok) {
        let message = `Server error: ${res.status}`;
        try {
          const errData = await res.json();
          if (typeof errData?.detail === 'string') {
            message = errData.detail;
          } else if (Array.isArray(errData?.detail) && errData.detail[0]?.msg) {
            message = errData.detail[0].msg;
          }
        } catch {
          // Keep default status message if response body is not JSON
        }
        throw new Error(message);
      }

      const data: HintResponse = await res.json();
      setHistory((prev) => [...prev, data]);
      setRoundNumber(data.round_number);
      setSolutionUnlocked(data.solution_unlocked);
      applyLineHighlights(data.highlighted_lines);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to reach Unwind AI backend.';
      setError(msg);
    } finally {
      setLoadingMode(null);
    }
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    callTutorApi(panelTab);
  };

  const handleSolved = async () => {
    setError(null);
    if (isRunningRef.current) {
      stopRun();
    }

    try {
      if (sessionId) {
        await fetch(`${API_BASE}/session/${encodeURIComponent(sessionId)}`, {
          method: 'DELETE',
        });
      }
    } catch {
      // Still clear local UI even if backend is temporarily unreachable
    }

    setHistory([]);
    setRoundNumber(0);
    setSolutionUnlocked(false);
    setUserPrompt('');
    setErrorOutput('');
    setStdin('');
    setRunOutcome('idle');
    applyLineHighlights([]);
    setSessionId(`ws-${crypto.randomUUID()}`);
  };

  const isBusy = loadingMode !== null;
  const isRunning = runnerStatus !== null;
  const headerBadgeText = solutionUnlocked
    ? `Hint: ${roundNumber}/${SOLUTION_UNLOCK_ROUND} · Unlocked`
    : `Hint: ${roundNumber}/${SOLUTION_UNLOCK_ROUND}`;

  const runBadge = (() => {
    if (runnerStatus === 'loading') {
      return { text: 'Loading Python...', className: 'bg-slate-300 text-slate-700' };
    }
    if (runnerStatus === 'running') {
      return { text: 'Running...', className: 'bg-sky-100 text-sky-800' };
    }
    switch (runOutcome) {
      case 'ok':
        return {
          text: errorOutput ? 'Exit 0' : 'Exit 0 · No output',
          className: 'bg-emerald-100 text-emerald-800',
        };
      case 'error':
        return { text: 'Exit 1', className: 'bg-red-100 text-red-700' };
      case 'timedOut':
        return { text: 'Timed out', className: 'bg-amber-100 text-amber-800' };
      case 'stopped':
        return { text: 'Stopped', className: 'bg-amber-100 text-amber-800' };
      default:
        return null;
    }
  })();

  const outputBorderClass =
    runOutcome === 'error' || runOutcome === 'timedOut'
      ? 'border-red-400/70 focus:border-red-500'
      : runOutcome === 'ok'
        ? 'border-emerald-500/60 focus:border-[#7BB899]'
        : 'border-slate-300 focus:border-[#7BB899]';

  return (
    <div className="flex flex-col h-screen w-full bg-[#F4EAE0] p-4 font-sans overflow-hidden">
      {/* Header Row */}
      <header className="flex justify-between items-center mb-4 px-2">
        <div className="flex items-center gap-2">
          <img
            src="/logo.png"
            alt="Unwind AI"
            className="h-14 w-auto object-contain"
          />
        </div>

        <div className="text-xl text-slate-800 font-medium">
          Session: Python Loops & Indexing
        </div>

        <div className="flex items-center gap-4 text-slate-800">
          <span
            className={`text-sm font-semibold px-3 py-1 rounded-full ${
              solutionUnlocked
                ? 'bg-[#7BB899]/30 text-[#102231]'
                : 'bg-white/70 text-slate-700'
            }`}
          >
            {headerBadgeText}
          </span>
          <button type="button" className="hover:text-slate-600 transition-colors" aria-label="Log out">
            <LogOut size={24} />
          </button>
          <button type="button" className="hover:text-slate-600 transition-colors" aria-label="Settings">
            <Settings size={24} />
          </button>
          <button type="button" className="hover:text-slate-600 transition-colors" aria-label="Profile">
            <UserCircle size={28} />
          </button>
        </div>
      </header>

      {/* Main Workspace Area */}
      <div className="flex flex-1 gap-4 overflow-hidden">
        {/* Left Column (Editor & Console) */}
        <div className="flex flex-col flex-1 gap-4 min-w-0">
          {/* Monaco Editor Container */}
          <div className="flex-1 bg-white rounded-3xl overflow-hidden shadow-sm flex flex-col p-4 relative min-h-0">
            <div className="flex items-center justify-between pb-3 mb-2 border-b border-slate-100">
              <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Python (Pyodide)
              </span>

              <div className="flex items-center gap-2">
                {isRunning && (
                  <span className="text-xs text-slate-500 flex items-center gap-1.5 mr-1">
                    <Loader2 size={13} className="animate-spin" />
                    {runnerStatus === 'loading' ? 'Loading Python...' : 'Running...'}
                  </span>
                )}

                {isRunning ? (
                  <button
                    type="button"
                    onClick={handleStopCode}
                    className="px-4 py-1.5 bg-red-500 hover:bg-red-600 text-white text-xs font-semibold rounded-full transition-colors flex items-center gap-1.5"
                  >
                    <Square size={12} fill="currentColor" />
                    Stop
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={handleRunCode}
                    className="px-4 py-1.5 bg-[#7BB899] hover:bg-[#6BA888] text-[#102231] text-xs font-semibold rounded-full transition-colors flex items-center gap-1.5"
                  >
                    <Play size={13} fill="currentColor" />
                    Run
                  </button>
                )}
              </div>
            </div>

            <div className="flex-1 rounded-xl overflow-hidden relative min-h-0">
              <Editor
                height="100%"
                defaultLanguage="python"
                value={code}
                onChange={(val) => setCode(val || '')}
                onMount={handleEditorMount}
                theme="light"
                options={{
                  minimap: { enabled: false },
                  fontSize: 14,
                  padding: { top: 12 },
                  scrollBeyondLastLine: false,
                }}
              />
            </div>
          </div>

          {/* Output / Console + Optional stdin */}
          <div className="h-48 bg-[#CFD5DC] rounded-3xl shadow-sm p-4 flex flex-col gap-2">
            <div className="flex items-center justify-between gap-2 px-1">
              <div className="flex items-center gap-2">
                <span className="text-slate-700 font-semibold text-sm">
                  Console Output
                </span>
                {runBadge && (
                  <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${runBadge.className}`}>
                    {runBadge.text}
                  </span>
                )}
              </div>
              <span className="text-[11px] text-slate-500">
                Auto-sent to Unwind Tutor (editable)
              </span>
            </div>

            <div className="flex flex-1 gap-3 min-h-0">
              <textarea
                value={errorOutput}
                onChange={(e) => setErrorOutput(e.target.value)}
                placeholder="Click Run to execute Python, or paste a traceback/output here."
                className={`flex-1 font-mono text-xs text-slate-800 bg-slate-200/70 p-3 rounded-xl border focus:outline-none resize-none ${outputBorderClass}`}
              />

              <div className="w-44 lg:w-52 flex flex-col gap-1 min-h-0">
                <label htmlFor="unwind-stdin" className="text-[11px] font-medium text-slate-600 px-1">
                  Input (stdin, optional)
                </label>
                <textarea
                  id="unwind-stdin"
                  value={stdin}
                  onChange={(e) => setStdin(e.target.value)}
                  placeholder="One line per input()"
                  className="flex-1 font-mono text-xs text-slate-700 bg-slate-200/70 p-2.5 rounded-xl border border-slate-300 focus:outline-none focus:border-[#7BB899] resize-none"
                />
              </div>
            </div>
          </div>
        </div>

        {/* Right Column (Tutor Panel) */}
        <div className="w-[380px] lg:w-[420px] bg-[#162736] rounded-3xl shadow-sm flex flex-col p-6 text-white overflow-hidden">
          <div className="flex items-center gap-2 mb-4 pb-3 border-b border-slate-700">
            <Sparkles className="text-[#7BB899]" size={20} />
            <h2 className="text-lg font-semibold tracking-wide">Unwind Tutor</h2>
          </div>

          {/* Mode Switch matching the two flowchart branches */}
          <div className="flex bg-[#10202D] p-1 rounded-full mb-4 text-xs font-medium">
            <button
              type="button"
              onClick={() => setPanelTab('hint')}
              className={`flex-1 flex items-center justify-center gap-1.5 py-2 rounded-full transition-colors ${
                panelTab === 'hint'
                  ? 'bg-[#7BB899] text-[#102231]'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              <Lightbulb size={14} />
              Debug / Hint
            </button>
            <button
              type="button"
              onClick={() => setPanelTab('explain')}
              className={`flex-1 flex items-center justify-center gap-1.5 py-2 rounded-full transition-colors ${
                panelTab === 'explain'
                  ? 'bg-[#7BB899] text-[#102231]'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              <Code2 size={14} />
              Explain Code
            </button>
          </div>

          {/* Scrollable Hint / Explanation Thread */}
          <div className="flex-1 overflow-y-auto pr-1 space-y-3 mb-4 min-h-0">
            {history.length === 0 && (
              <div className="p-4 bg-[#23384A]/60 border border-slate-700/60 rounded-2xl text-xs text-slate-300 leading-relaxed">
                {panelTab === 'hint'
                  ? 'Run your code, then tell Unwind AI what went wrong below. Round 1 starts with a tailored question, Round 2 highlights likely lines, Round 3 gives pseudo-code—and unlocks the solution if you still want it.'
                  : 'No error? Ask how your code works or what you could improve without advancing your hint count.'}
              </div>
            )}

            {history.map((item, idx) => (
              <div
                key={`${item.hint_type}-${idx}`}
                className={`p-4 rounded-2xl border ${
                  item.hint_type === 'solution'
                    ? 'bg-[#1D3B36] border-[#7BB899]/60'
                    : 'bg-[#23384A] border-[#7BB899]/30'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="text-[11px] font-semibold text-[#7BB899] uppercase tracking-wider">
                    {formatBadgeLabel(item)}
                  </span>
                  {item.fallback_used && (
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-200 border border-amber-400/30">
                      Safe fallback
                    </span>
                  )}
                </div>

                <p className="text-sm text-slate-100 leading-relaxed whitespace-pre-wrap">
                  {item.message}
                </p>

                {item.hint_type === 'solution' && item.solution && (
                  <pre className="mt-3 p-3 bg-[#10202D] border border-slate-700 rounded-xl text-xs font-mono text-emerald-100 overflow-x-auto">
                    <code>{item.solution}</code>
                  </pre>
                )}

                {item.highlighted_lines.length > 0 && (
                  <p className="mt-2 text-xs text-slate-400">
                    Focus area: Line(s) {item.highlighted_lines.join(', ')}
                  </p>
                )}

                {item.rag_grounded && item.citations.length > 0 ? (
                  <div className="mt-2.5 pt-2.5 border-t border-slate-700/60">
                    <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                      <BookOpen size={11} className="text-[#7BB899]" />
                      <span>Python 3.14 Docs</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {item.citations.map((cit) => (
                        <span
                          key={cit}
                          className="text-[11px] font-mono px-2 py-0.5 rounded-md bg-[#10202D] text-[#A8DEC2] border border-[#7BB899]/30"
                        >
                          {cit}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : !item.fallback_used ? (
                  <p className="mt-2.5 pt-2 border-t border-slate-700/60 text-[11px] text-slate-400 italic">
                    General Python guidance (no matching local 3.14 doc)
                  </p>
                ) : null}
                
              </div>
            ))}
            <div ref={threadEndRef} />
          </div>

          {error && (
            <div className="mb-3 p-3 bg-red-500/20 border border-red-500/40 text-red-200 text-xs rounded-xl">
              {error}
            </div>
          )}

          {/* Single-Box Gate Form */}
          <form onSubmit={handleFormSubmit} className="flex flex-col gap-3 text-xs">
            <div>
              <label
                htmlFor="unwind-prompt"
                className="block text-slate-300 font-medium mb-1"
              >
                {panelTab === 'hint'
                  ? 'What do you need help with?'
                  : 'What would you like to understand?'}
              </label>
              <textarea
                id="unwind-prompt"
                value={userPrompt}
                onChange={(e) => setUserPrompt(e.target.value)}
                placeholder={
                  panelTab === 'hint'
                    ? 'e.g., My loop crashes with IndexError on the last item.'
                    : 'e.g., How does range(len(items)) work here?'
                }
                className="w-full h-20 bg-[#23384A] text-slate-100 rounded-xl p-3 border border-slate-700 focus:outline-none focus:border-[#7BB899] resize-none"
                required
              />
            </div>

            {panelTab === 'explain' ? (
              <button
                type="submit"
                disabled={isBusy || !sessionId}
                className="w-full py-3 bg-[#7BB899] hover:bg-[#6BA888] text-[#102231] font-semibold rounded-full transition-colors flex items-center justify-center gap-2 text-sm disabled:opacity-50"
              >
                {loadingMode === 'explain' ? (
                  <span>Thinking...</span>
                ) : (
                  <>
                    <span>Explain My Code</span>
                    <Send size={16} />
                  </>
                )}
              </button>
            ) : roundNumber === 0 ? (
              <button
                type="submit"
                disabled={isBusy || !sessionId}
                className="w-full py-3 bg-[#7BB899] hover:bg-[#6BA888] text-[#102231] font-semibold rounded-full transition-colors flex items-center justify-center gap-2 text-sm disabled:opacity-50"
              >
                {loadingMode === 'hint' ? (
                  <span>Generating Hint...</span>
                ) : (
                  <>
                    <span>Ask Unwind AI</span>
                    <Send size={16} />
                  </>
                )}
              </button>
            ) : (
              <div className="flex flex-col gap-2">
                {solutionUnlocked && (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => callTutorApi('reveal_solution')}
                    className="w-full py-2.5 bg-amber-400 hover:bg-amber-300 text-[#102231] font-semibold rounded-full transition-colors flex items-center justify-center gap-2 text-xs disabled:opacity-50"
                  >
                    <Eye size={15} />
                    {loadingMode === 'reveal_solution' ? 'Loading Solution...' : 'View Solution'}
                  </button>
                )}

                <div className="flex gap-2">
                  <button
                    type="submit"
                    disabled={isBusy}
                    className="flex-1 py-2.5 bg-[#7BB899] hover:bg-[#6BA888] text-[#102231] font-semibold rounded-full transition-colors flex items-center justify-center gap-1.5 text-xs disabled:opacity-50"
                  >
                    <Send size={14} />
                    {loadingMode === 'hint' ? 'Generating...' : 'Next Hint'}
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={handleSolved}
                    className="flex-1 py-2.5 bg-[#23384A] hover:bg-[#2F4960] text-white border border-[#7BB899]/50 font-semibold rounded-full transition-colors flex items-center justify-center gap-1.5 text-xs disabled:opacity-50"
                  >
                    <CheckCircle2 size={14} />
                    Solved
                  </button>
                </div>

                {!solutionUnlocked && (
                  <p className="text-center text-[11px] text-slate-400">
                    {SOLUTION_UNLOCK_ROUND - roundNumber} more hint round(s) before solution unlocks
                  </p>
                )}
              </div>
            )}
          </form>
        </div>
      </div>
    </div>
  );
}