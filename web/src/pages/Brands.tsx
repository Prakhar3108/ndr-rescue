import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { api, type Brand } from "../api";
import { Problem } from "../components/State";
import { ACTION, LANGUAGE } from "../labels";

const ACTIONS = ["reattempt", "address", "prepaid", "rto"];

export function Brands() {
  const q = useQuery({ queryKey: ["brands"], queryFn: () => api<Brand[]>("/brands") });
  if (q.error && !q.data) return <Problem error={q.error} retry={() => q.refetch()} />;
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl p-4 md:p-8">
        <h1 className="text-xl font-semibold">Brand settings</h1>
        <p className="mt-1 mb-5 max-w-prose text-muted">Open a brand to choose what the assistant may do for it. Anything you switch off goes to the desk instead. No setting allows discounts or refunds.</p>
        {q.isPending && <p className="text-muted">Loading…</p>}
        {q.data?.length === 0 && <p className="text-muted">Brands appear here once their first failed delivery arrives.</p>}
        <div className="space-y-2">{q.data?.map((b) => <Editor key={b.brand} brand={b} />)}</div>
      </div>
    </div>
  );
}

function Editor({ brand }: { brand: Brand }) {
  const client = useQueryClient();
  const [b, setB] = useState(brand);
  const dirty = JSON.stringify(b) !== JSON.stringify(brand);
  const save = useMutation({
    mutationFn: () => { const { brand: name, ...body } = b; return api(`/brands/${encodeURIComponent(name)}`, body, "PUT"); },
    onSuccess: () => client.invalidateQueries({ queryKey: ["brands"] }),
  });
  // Keep the order the server uses, or a setting switched off and on again looks unsaved
  const toggle = (key: "allowed_actions" | "languages", v: string) =>
    setB({ ...b, [key]: (key === "languages" ? Object.keys(LANGUAGE) : ACTIONS).filter((x) => b[key].includes(x) !== (x === v)) });
  const hours = Array.from({ length: 25 }, (_, h) => h);
  return (
    <details className="card group">
      <summary className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-4 py-3 hover:bg-canvas">
        <span className="flex-1 font-semibold">{b.brand}</span>
        <span className="text-[13px] text-muted">{b.tone === "formal" ? "Formal" : "Friendly"} · {b.allowed_actions.length} of 4 actions · {b.contact_from_hour}:00 to {b.contact_until_hour}:00</span>
        <ChevronDown aria-hidden size={18} className="text-muted transition-transform group-open:rotate-180" />
      </summary>
      <form className="grid gap-4 border-t border-line p-4 md:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Checks title="The assistant may" options={ACTIONS} names={ACTION} on={b.allowed_actions} toggle={(v) => toggle("allowed_actions", v)} />
        <Checks title="Languages" options={Object.keys(LANGUAGE)} names={LANGUAGE} on={b.languages} toggle={(v) => toggle("languages", v)} />
        <label><span className="label">Greeting</span>
          <select className="field" value={b.tone} onChange={(e) => setB({ ...b, tone: e.target.value })}><option value="friendly">Friendly</option><option value="formal">Formal</option></select></label>
        <fieldset><legend className="label">Send first messages between</legend>
          <div className="flex items-center gap-2">
            <select className="field" aria-label="From" value={b.contact_from_hour} onChange={(e) => setB({ ...b, contact_from_hour: +e.target.value })}>{hours.slice(0, 24).map((h) => <option key={h} value={h}>{h}:00</option>)}</select>
            and
            <select className="field" aria-label="Until" value={b.contact_until_hour} onChange={(e) => setB({ ...b, contact_until_hour: +e.target.value })}>{hours.slice(1).map((h) => <option key={h} value={h}>{h}:00</option>)}</select>
          </div></fieldset>
        <label className="flex items-center gap-2 md:col-span-2"><input type="checkbox" className="size-4 accent-brand" checked={b.ask_if_arrived} onChange={() => setB({ ...b, ask_if_arrived: !b.ask_if_arrived })} />After a booked slot, ask the customer once whether the parcel came</label>
        <div className="flex items-center gap-3 md:col-span-2">
          <button className="btn btn-main" disabled={!dirty || save.isPending || !b.languages.length}>{save.isPending ? "Saving…" : "Save"}</button>
          {!b.languages.length && <span className="text-bad">Pick at least one language.</span>}
          {save.error && <span role="alert" className="text-bad">{(save.error as Error).message}</span>}
          {save.isSuccess && !dirty && <span role="status">Saved. New messages use this right away.</span>}
        </div>
      </form>
    </details>
  );
}

function Checks({ title, options, names, on, toggle }: { title: string; options: string[]; names: Record<string, string>; on: string[]; toggle: (v: string) => void }) {
  return (
    <fieldset><legend className="label">{title}</legend>
      {options.map((o) => <label key={o} className="flex items-center gap-2 py-1"><input type="checkbox" className="size-4 accent-brand" checked={on.includes(o)} onChange={() => toggle(o)} />{names[o]}</label>)}
    </fieldset>
  );
}
