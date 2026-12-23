import { stateOf } from "../labels";

const TONE = { good: "text-good-text", warn: "text-[#8a5a00]", bad: "text-bad", quiet: "text-muted" };

/** Status as icon and words, never colour alone. */
export function State({ row }: { row: { status: string; outcome: string | null; assigned_to?: string | null } }) {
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
