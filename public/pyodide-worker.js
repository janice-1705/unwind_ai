// public/pyodide-worker.js
// Standalone ES module Web Worker — served directly from /public so Next.js/Turbopack skips bundling it.

// Paste the exact base URL for Pyodide 314.0.8 from pyodide.org (MUST end with "/").
// For offline viva mode later, extract the release files into public/pyodide/ and change this to "/pyodide/".
const PYODIDE_BASE_URL = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/';

let pyodidePromise = null;

async function getPyodide() {
  if (PYODIDE_BASE_URL.includes('REPLACE_WITH_')) {
    throw new Error(
      'Set PYODIDE_BASE_URL in public/pyodide-worker.js using the exact 314.0.8 URL from pyodide.org.'
    );
  }

  if (!pyodidePromise) {
    self.postMessage({ type: 'status', status: 'loading' });

    pyodidePromise = (async () => {
      // Pyodide 314.0.0+ requires ES module dynamic import (importScripts() is no longer supported).
      const { loadPyodide } = await import(`${PYODIDE_BASE_URL}pyodide.mjs`);
      const instance = await loadPyodide({ indexURL: PYODIDE_BASE_URL });
      self.postMessage({ type: 'status', status: 'ready' });
      return instance;
    })().catch((err) => {
      // Reset cached promise so a temporary network hiccup doesn't break future runs.
      pyodidePromise = null;
      throw err;
    });
  }

  return pyodidePromise;
}

self.onmessage = async (event) => {
  const { type, id, code, stdin } = event.data || {};
  if (type !== 'run') return;

  try {
    const pyodide = await getPyodide();

    const stdoutChunks = [];
    const stderrChunks = [];

    pyodide.setStdout({ batched: (line) => stdoutChunks.push(line) });
    pyodide.setStderr({ batched: (line) => stderrChunks.push(line) });

    // Non-interactive stdin buffer so input() reads lines instead of hanging the worker.
    const stdinLines = typeof stdin === 'string' && stdin.length > 0 ? stdin.split(/\r?\n/) : [];
    let stdinIndex = 0;

    pyodide.setStdin({
      stdin: () => {
        if (stdinIndex >= stdinLines.length) {
          return undefined; // Signals EOF so Python raises EOFError cleanly
        }
        return stdinLines[stdinIndex++];
      },
    });

    // Fresh __main__ namespace per run so deleted variables from Run 1 don't leak into Run 2.
    const globals = pyodide.runPython('{"__name__": "__main__"}');
    let exitCode = 0;

    try {
      await pyodide.runPythonAsync(code, { globals });
    } catch (err) {
      exitCode = 1;
      stderrChunks.push(err instanceof Error ? err.message : String(err));
    } finally {
      globals.destroy();
    }

    self.postMessage({
      type: 'result',
      id,
      stdout: stdoutChunks.join('\n'),
      stderr: stderrChunks.join('\n'),
      exitCode,
    });
  } catch (err) {
    self.postMessage({
      type: 'error',
      id,
      error: err instanceof Error ? err.message : String(err),
    });
  }
};