import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type EvalReport, type Metrics } from "../api";
import { Problem } from "../components/State";
import { LANGUAGE, OUTCOME, REASON, minutes, rupees } from "../labels";

const SETS = [["samples", "300 sample conversations"], ["hard", "Hard cases"], ["heldout", "Held-out set 1"], ["heldout2", "Held-out set 2"], ["heldout3", "Held-out set 3"], ["heldout4", "Held-out set 4"], ["heldout5", "Held-out set 5, indirect wording"]] as const;

export function Numbers() {
  const [source, setSource] = useState("");
  const q = useQuery({ queryKey: ["metrics", source], queryFn: () => api<Metrics>(`/metrics?source=${source}`), refetchInterval: 5000 });
  const ev = useQuery({ queryKey: ["evaluation"], queryFn: () => api<EvalReport>("/evaluation"), staleTime: Infinity });
  if (q.error && !q.data) return <Problem error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return <p className="p-8 text-center text-muted">Loading…</p>;
  const m = q.data;
  const steps: [string, number][] = [["Contacted", m.contacted], ["Replied", m.replied], ["Resolved", m.resolved], ["Rescued", m.rescued]];

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl space-y-6 p-4 md:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">How the pilot is doing</h1>
            {source === "" && m.examples > 0 && <p className="text-[13px] text-muted">Includes {m.examples} example customers, played when this demo started.</p>}
          </div>
          <select className="field w-auto" aria-label="Which conversations" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">All conversations</option><option value="pilot">Pilot</option><option value="example">Examples</option><option value="demo">Tried by hand</option><option value="eval">Automated tests</option>
          </select>
        </div>

        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Tile label="Rescued" value={m.rescued_pct == null ? "–" : `${m.rescued_pct}%`} note={`${m.rescued} of ${m.contacted} contacted`} />
          <Tile label="Cost per rescue" value={m.cost_per_rescue_inr == null ? "–" : rupees(m.cost_per_rescue_inr, 2)} note={`${rupees(m.cost_inr, 2)} in total. Limit is ₹10`} met={m.cost_per_rescue_inr == null ? undefined : m.cost_per_rescue_inr < 10} />
          <Tile label="Median time to resolve" value={m.median_minutes_to_resolve == null ? "–" : minutes(m.median_minutes_to_resolve)} note={"From first message. Goal is under 2\u00a0h"} met={m.median_minutes_to_resolve == null ? undefined : m.median_minutes_to_resolve < 120} />
          <Tile label="Waiting for the desk" value={String(m.needs_desk)} note={`${m.with_person} taken over now`} />
        </div>
        <p className="max-w-prose text-muted">Rescued means the TMS has confirmed a new delivery slot. It does not yet mean delivered. The two boxes below answer that.</p>

        <div className="grid gap-6 md:grid-cols-2">
          <section className="card p-4">
            <h2 className="mb-1 font-semibold">Did the booked parcel arrive?</h2>
            <p className="mb-2 text-[13px] text-muted">The TMS does not say, so we ask the customer once, after the slot. Goal is over 70% yes.</p>
            <Counts inOrder data={{ a: m.arrival.yes, b: m.arrival.no, c: m.arrival.asked - m.arrival.yes - m.arrival.no }} names={{ a: "Yes, it came", b: "No, it did not", c: "No answer yet" }} />
          </section>
          <section className="card p-4">
            <h2 className="mb-1 font-semibold">With and without the assistant</h2>
            <p className="mb-2 text-[13px] text-muted">Some fresh failures are left to the desk, by lot. Everyone assigned counts, reached or not.</p>
            <table className="w-full text-left tabular-nums">
              <thead className="text-[13px] text-muted"><tr><th className="pb-1 font-medium">Group</th><th className="pb-1 text-right font-medium">Shipments</th><th className="pb-1 text-right font-medium">Booked again</th><th className="pb-1 text-right font-medium">Returned</th></tr></thead>
              <tbody>{([["Assistant", m.groups.assistant], ["Desk only (hold-out)", m.groups.holdout]] as const).map(([label, g]) => (
                <tr key={label} className="border-t border-line"><td className="py-1.5">{label}</td><td className="text-right">{g.shipments}</td><td className="text-right">{share(g.booked, g.shipments)}</td><td className="text-right">{share(g.returned, g.shipments)}</td></tr>
              ))}</tbody>
            </table>
            {m.groups.holdout.shipments < 100 && <p className="mt-2 text-[13px] text-muted">Too few to compare yet. Wait for at least 100 in the hold-out.</p>}
          </section>
        </div>

        <section className="card p-4">
          <h2 className="mb-3 font-semibold">From first message to rescue</h2>
          <div className="space-y-2">{steps.map(([label, n]) => <Bar key={label} label={label} n={n} of={m.contacted} />)}</div>
          {m.fixed_waiting_for_slot > 0 && <p className="mt-3 text-muted">{m.fixed_waiting_for_slot} more have a fixed address or online payment but no slot yet.</p>}
        </section>

        <section className="card overflow-x-auto p-4">
          <h2 className="mb-3 font-semibold">By failure reason</h2>
          <table className="w-full min-w-[480px] text-left tabular-nums">
            <thead className="text-[13px] text-muted"><tr><th className="pb-2 font-medium">Reason</th><th className="pb-2 text-right font-medium">Contacted</th><th className="pb-2 text-right font-medium">Rescued</th><th className="pb-2 text-right font-medium">Returning</th><th className="pb-2 text-right font-medium">With the desk</th></tr></thead>
            <tbody>
              {Object.entries(m.by_reason).map(([k, r]) => (
                <tr key={k} className="border-t border-line"><td className="py-2">{REASON[k] ?? k}</td><td className="text-right">{r.contacted}</td><td className="text-right">{r.rescued} ({Math.round((100 * r.rescued) / r.contacted)}%)</td><td className="text-right">{r.returned}</td><td className="text-right">{r.desk}</td></tr>
              ))}
              {m.contacted === 0 && <tr><td colSpan={5} className="border-t border-line py-4 text-muted">Nobody has been contacted yet.</td></tr>}
            </tbody>
          </table>
        </section>

        <div className="grid gap-6 md:grid-cols-2">
          <section className="card p-4"><h2 className="mb-2 font-semibold">Outcomes</h2><Counts data={m.outcomes} names={OUTCOME} /></section>
          <section className="card p-4"><h2 className="mb-2 font-semibold">Languages</h2><Counts data={m.languages} names={LANGUAGE} /></section>
          <section className="card p-4"><h2 className="mb-2 font-semibold">Why parcels go back</h2><Counts data={m.return_reasons} names={{}} /></section>
          <section className="card p-4">
            <h2 className="mb-2 font-semibold">“Nobody came”</h2>
            <p className="mb-2">{m.claimed_no_visit} {m.claimed_no_visit === 1 ? "customer says" : "customers say"} the courier never came or called.</p>
            <Counts data={m.claimed_no_visit_by_city} names={{}} />
            <p className="mt-2 text-[13px] text-muted">A claim, not proof. Compare it with the courier's GPS before raising it.</p>
          </section>
          <section className="card p-4">
            <h2 className="mb-2 font-semibold">Writing to the TMS</h2>
            <Counts data={{ a: m.writes_confirmed, b: m.writes_retried, c: m.writes_pending }} names={{ a: "Confirmed writes", b: "Needed a retry", c: "Still trying" }} />
          </section>
          <section className="card p-4">
            <h2 className="mb-2 font-semibold">Accuracy on test conversations</h2>
            {SETS.map(([k, label]) => { const s = ev.data?.[k]; return s && <p key={k} className="flex justify-between border-t border-line py-1.5 first-of-type:border-0"><span>{label}</span><span className="tabular-nums">{s.passed} of {s.total}</span></p>; })}
            <p className="mt-2 text-[13px] text-muted">Scores after tuning, with {ev.data?.llm ?? "the rules"}. The honest numbers are the first runs on new wording: 82 to 91% with rules alone, and on very indirect wording 55% with rules, 86% with the LLM.</p>
          </section>
        </div>
      </div>
    </div>
  );
}

const share = (n: number, of: number) => (of ? `${n} (${Math.round((100 * n) / of)}%)` : "–");

function Tile({ label, value, note, met }: { label: string; value: string; note: string; met?: boolean }) {
  return (
    <div className="card p-4">
      <p className="text-[13px] font-medium text-muted">{label}</p>
      <p className="mt-1 flex flex-wrap items-center gap-x-2 text-2xl font-semibold">{value}{met !== undefined && <span className={`rounded-full px-2 py-0.5 text-[12px] font-medium ${met ? "bg-good/10 text-good-text" : "bg-warn/20 text-[#8a5a00]"}`}>{met ? "✓ on target" : "not there yet"}</span>}</p>
      <p className="mt-1 text-[13px] text-muted">{note}</p>
    </div>
  );
}

function Bar({ label, n, of }: { label: string; n: number; of: number }) {
  const pct = of ? (100 * n) / of : 0;
  return (
    <div className="grid grid-cols-[84px_1fr_96px] items-center gap-3" title={`${label}: ${n} (${Math.round(pct)}% of contacted)`}>
      <span>{label}</span>
      <span className="h-4"><span className="block h-full rounded-r bg-data" style={{ width: `${pct}%`, minWidth: n ? 3 : 0 }} /></span>
      <span className="text-right tabular-nums">{n} <span className="text-muted">({Math.round(pct)}%)</span></span>
    </div>
  );
}

function Counts({ data, names, inOrder = false }: { data: Record<string, number>; names: Record<string, string>; inOrder?: boolean }) {
  const rows = inOrder ? Object.entries(data) : Object.entries(data).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return <p className="text-muted">Nothing yet.</p>;
  return <>{rows.map(([k, n]) => <p key={k} className="flex justify-between border-t border-line py-1.5 first-of-type:border-0"><span>{names[k] ?? k}</span><span className="tabular-nums">{n}</span></p>)}</>;
}
