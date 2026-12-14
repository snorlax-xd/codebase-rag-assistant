"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { motion } from "framer-motion";

import { PREFERENCES_EVENT, readPreferences, type Preferences } from "@/lib/preferences";

// Monaco is bundled from the npm package instead of being fetched at runtime from
// cdn.jsdelivr.net (the @monaco-editor/loader default): no third-party script on the app
// origin, the editor works offline, and the audited monaco-editor/dompurify versions are
// the ones that actually run (CM-100, CM-063).
const MonacoEditor = dynamic(
  async () => {
    const [{ default: Editor, loader }, monaco] = await Promise.all([
      import("@monaco-editor/react"),
      import("monaco-editor"),
    ]);
    (self as unknown as { MonacoEnvironment: unknown }).MonacoEnvironment = {
      getWorker(_workerId: string, label: string) {
        if (label === "typescript" || label === "javascript") {
          return new Worker(new URL("monaco-editor/language/typescript/ts.worker.js", import.meta.url), {
            type: "module",
          });
        }
        return new Worker(new URL("monaco-editor/editor/editor.worker.js", import.meta.url), {
          type: "module",
        });
      },
    };
    loader.config({ monaco });
    return Editor;
  },
  {
    ssr: false,
    loading: () => (
      <motion.div
        animate={{ opacity: [0.4, 0.8, 0.4] }}
        transition={{ duration: 1.5, repeat: Infinity }}
        className="flex h-full items-center justify-center text-sm text-zinc-500"
      >
        Initializing editor...
      </motion.div>
    ),
  }
);

type CodeEditorProps = {
  value: string;
  language?: string;
  path?: string;
  readOnly?: boolean;
  /** Line number of the first line shown (a retrieved piece starts mid-file). */
  firstLine?: number;
};

/** Editor font size from the Settings preference (decision D3), live across pages. */
function useEditorFontSize(): number {
  const [size, setSize] = useState(13);
  useEffect(() => {
    queueMicrotask(() => setSize(readPreferences().editorFontSize));
    const onChange = (e: Event) => setSize((e as CustomEvent<Preferences>).detail.editorFontSize);
    window.addEventListener(PREFERENCES_EVENT, onChange);
    return () => window.removeEventListener(PREFERENCES_EVENT, onChange);
  }, []);
  return size;
}

export default function CodeEditor({
  value,
  language = "typescript",
  path,
  readOnly = true,
  firstLine = 1,
}: CodeEditorProps) {
  const fontSize = useEditorFontSize();
  return (
    <MonacoEditor
      height="100%"
      language={language}
      path={path}
      value={value}
      theme="vs-dark"
      options={{
        readOnly,
        minimap: { enabled: false },
        fontSize,
        lineHeight: Math.round(fontSize * 1.7),
        lineNumbers: firstLine > 1 ? (n: number) => String(n + firstLine - 1) : "on",
        fontFamily: "var(--font-geist-mono), ui-monospace, monospace",
        scrollBeyondLastLine: false,
        padding: { top: 16, bottom: 16 },
        renderLineHighlight: "line",
        roundedSelection: true,
        smoothScrolling: true,
        cursorBlinking: "smooth",
        overviewRulerLanes: 0,
        hideCursorInOverviewRuler: true,
        scrollbar: {
          verticalScrollbarSize: 8,
          horizontalScrollbarSize: 8,
        },
      }}
    />
  );
}
