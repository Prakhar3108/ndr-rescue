import { Component, type ReactNode } from "react";
import { stateOf } from "../labels";

/** A fault in one screen shows a way out instead of a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div role="alert" className="p-10 text-center">
        <p>This screen stopped working. Your data is safe.</p>
        <button className="btn mt-3" onClick={() => window.location.reload()}>Reload</button>
      </div>
    );
  }
}

const TONE = { good: "text-good-text", warn: "text-[#8a5a00]", bad: "text-bad", quiet: "text-muted" };

/** Status as icon and words, never colour alone. */
export function State({ row }: { row: { status: string; outcome: string | null; assigned_to?: string | null; group?: string | null } }) {
  const s = stateOf(row);
  return <span className={`font-medium ${TONE[s.tone]}`}><span aria-hidden className="mr-1 inline-block w-3 text-center">{s.icon}</span>{s.text}</span>;
}

export function Problem({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div role="alert" className="p-6 text-center">
      <p className="text-bad">{(error as Error).message}</p>
      {retry && <button className="btn mt-3" onClick={retry}>Try again</button>}
    </div>
  );
}
