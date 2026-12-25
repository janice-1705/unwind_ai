// lib/pythonRunner.ts
// Client-side Python execution adapter backed by /public/pyodide-worker.js.

export type SupportedLanguage = 'python';
export type RunnerStatus = 'loading' | 'running';

export interface RunCodeResult {
  stdout: string;
  stderr: string;
  exitCode: number;
  timedOut?: boolean;
  stopped?: boolean;
}

export interface RunCodeOptions {
  /** Max execution time AFTER Pyodide finishes loading (default: 5000 ms). */
  timeoutMs?: number;
  onStatus?: (status: RunnerStatus) => void;
}

type WorkerMessage =
  | { type: 'status'; status: 'loading' | 'ready' }
  | { type: 'result'; id: number; stdout?: string; stderr?: string; exitCode?: number }
  | { type: 'error'; id: number; error?: string };

interface ActiveRun {
  id: number;
  timer: ReturnType<typeof setTimeout> | null;
  timeoutMs: number;
  onStatus?: (status: RunnerStatus) => void;
  resolve: (result: RunCodeResult) => void;
}

const DEFAULT_TIMEOUT_MS = 5000;

let worker: Worker | null = null;
let pyodideReady = false;
let nextRequestId = 1;
let activeRun: ActiveRun | null = null;

/**
 * Removes Pyodide's internal _pyodide/_base.py frames from Python tracebacks
 * so students (and Gemini) only see frames from "<exec>" and the error line.
 */
export function cleanPyodideTraceback(stderr: string): string {
  const trimmed = stderr.trim();
  if (!trimmed) return '';

  const header = 'Traceback (most recent call last):';
  const headerIdx = trimmed.indexOf(header);
  const execIdx = trimmed.indexOf('  File "<exec>"');

  if (headerIdx !== -1 && execIdx !== -1 && execIdx > headerIdx) {
    const prefix = trimmed.slice(0, headerIdx);
    return `${prefix}${header}\n${trimmed.slice(execIdx)}`.trimEnd();
  }

  return trimmed;
}

function clearRunTimer(run: ActiveRun) {
  if (run.timer !== null) {
    clearTimeout(run.timer);
    run.timer = null;
  }
}

function resetWorker() {
  if (worker) {
    worker.terminate();
    worker = null;
  }
  // A fresh worker must re-initialize Pyodide (from browser cache) before timing starts.
  pyodideReady = false;
}

function startExecutionTimer(run: ActiveRun) {
  if (run.timer !== null) return;

  run.timer = setTimeout(() => {
    if (activeRun?.id !== run.id) return;
    resetWorker();
    activeRun = null;
    run.resolve({
      stdout: '',
      stderr: `Execution timed out after ${run.timeoutMs / 1000}s (possible infinite loop). Runner was reset.`,
      exitCode: 1,
      timedOut: true,
    });
  }, run.timeoutMs);
}

function getWorker(): Worker {
  if (typeof window === 'undefined') {
    throw new Error('Pyodide can only run in the browser.');
  }

  if (worker) return worker;

  const instance = new Worker('/pyodide-worker.js', { type: 'module' });

  instance.onmessage = (event: MessageEvent<WorkerMessage>) => {
    const data = event.data;
    if (!data) return;

    if (data.type === 'status') {
      if (data.status === 'loading') {
        activeRun?.onStatus?.('loading');
      } else if (data.status === 'ready') {
        pyodideReady = true;
        if (activeRun) {
          activeRun.onStatus?.('running');
          startExecutionTimer(activeRun);
        }
      }
      return;
    }

    if (!activeRun || data.id !== activeRun.id) return;

    const current = activeRun;
    activeRun = null;
    clearRunTimer(current);

    if (data.type === 'result') {
      current.resolve({
        stdout: data.stdout ?? '',
        stderr: cleanPyodideTraceback(data.stderr ?? ''),
        exitCode: typeof data.exitCode === 'number' ? data.exitCode : 1,
      });
      return;
    }

    if (data.type === 'error') {
      current.resolve({
        stdout: '',
        stderr: data.error || 'Python worker encountered an unexpected error.',
        exitCode: 1,
      });
    }
  };

  instance.onerror = (event: ErrorEvent) => {
    const current = activeRun;
    activeRun = null;
    if (current) clearRunTimer(current);
    resetWorker();

    current?.resolve({
      stdout: '',
      stderr: event.message || 'Failed to start the Python worker.',
      exitCode: 1,
    });
  };

  instance.onmessageerror = () => {
    const current = activeRun;
    activeRun = null;
    if (current) clearRunTimer(current);
    resetWorker();

    current?.resolve({
      stdout: '',
      stderr: 'Could not read response from the Python worker.',
      exitCode: 1,
    });
  };

  worker = instance;
  return instance;
}

/**
 * Runs code inside the Pyodide Web Worker.
 * Throws if an unsupported language is passed or if a run is already active.
 */
export function runCode(
  code: string,
  language: SupportedLanguage = 'python',
  stdin = '',
  options: RunCodeOptions = {}
): Promise<RunCodeResult> {
  if (language !== 'python') {
    return Promise.reject(new Error(`Language "${language}" is not supported in this MVP.`));
  }

  if (activeRun) {
    return Promise.reject(new Error('Code is already running. Click Stop first.'));
  }

  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const id = nextRequestId++;

  return new Promise<RunCodeResult>((resolve) => {
    const run: ActiveRun = {
      id,
      timer: null,
      timeoutMs,
      onStatus: options.onStatus,
      resolve,
    };

    activeRun = run;

    try {
      const instance = getWorker();
      if (pyodideReady) {
        run.onStatus?.('running');
        startExecutionTimer(run);
      } else {
        run.onStatus?.('loading');
      }

      instance.postMessage({ type: 'run', id, code, stdin });
    } catch (err) {
      clearRunTimer(run);
      activeRun = null;
      resetWorker();
      resolve({
        stdout: '',
        stderr: err instanceof Error ? err.message : String(err),
        exitCode: 1,
      });
    }
  });
}

/** Terminates the active worker immediately (used by the Stop button and unmount cleanup). */
export function stopRun(): void {
  const current = activeRun;
  activeRun = null;
  if (current) clearRunTimer(current);
  resetWorker();

  current?.resolve({
    stdout: '',
    stderr: 'Execution stopped.',
    exitCode: 1,
    stopped: true,
  });
}