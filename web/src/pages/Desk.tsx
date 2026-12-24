import { Package, Search, SlidersHorizontal } from "lucide-react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Brand, type Metrics, type Row } from "../api";
import { ErrorBoundary, Problem, State } from "../components/State";
import { Workspace } from "../components/Workspace";
import { REASON_ICON } from "../components/reasons";
import { LANGUAGE, REASON, ago, minutes, rupees, stateOf } from "../labels";

const TABS: { id: string; label: string; count?: (m: Metrics) => number; more?: boolean }[] = [
  { id: "desk", label: "Needs the desk", count: (m) => m.needs_desk },
  { id: "waiting", label: "Waiting", count: (m) => m.waiting },
  { id: "rescheduled", label: "Booked", count: (m) => m.rescued },
  { id: "", label: "All" },
  { id: "human", label: "Taken over", count: (m) => m.with_person, more: true },
  { id: "rto", label: "Returning", count: (m) => m.outcomes.rto ?? 0, more: true },
  { id: "new", label: "Not contacted", more: true },
];
const RING = { good: "bg-good/10 text-good-text", warn: "bg-warn/20 text-[#8a5a00]", bad: "bg-bad/10 text-bad", quiet: "bg-canvas text-muted" };

export function Desk() {
  const { id } = useParams();
  const go = useNavigate();
  const [picked, setState] = useState<string | null>(null);
  const [filters, setFilters] = useState({ reason: "", language: "", brand: "", source: "" });
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const q = useDeferredValue(search);
  const metrics = useQuery({ queryKey: ["metrics", ""], queryFn: () => api<Metrics>("/metrics"), refetchInterval: 8000 });
  const waiting = metrics.data?.needs_desk ?? 0;
  const state = picked ?? (waiting ? "desk" : ""); // open on what needs a person, if anything does
  useEffect(() => { document.title = waiting ? `(${waiting}) NDR Rescue` : "NDR Rescue"; }, [waiting]);
  const params = new URLSearchParams({ state, q, page: String(page), ...filters });

  const list = useQuery({
    queryKey: ["shipments", params.toString()], queryFn: () => api<{ total: number; per_page: number; rows: Row[] }>(`/shipments?${params}`),
    refetchInterval: 4000, placeholderData: keepPreviousData,
  });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api<Brand[]>("/brands"), staleTime: 60000 });
  const client = useQueryClient();
  const outreach = useMutation({ mutationFn: () => api<{ contacted: number }>("/outreach", { limit: 10 }), onSettled: () => client.invalidateQueries() });

  const set = (patch: Partial<typeof filters>) => { setFilters({ ...filters, ...patch }); setPage(1); };
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / list.data.per_page)) : 1;
  const active = Object.values(filters).filter(Boolean).length;
  const filtered = !!(state || q || active);

  return (
    <div className="flex h-full">
      <section aria-label="Shipments" className={`w-full flex-col border-r border-line bg-white lg:flex lg:w-[370px] lg:shrink-0 ${id ? "hidden" : "flex"}`}>
        <div className="space-y-2 border-b border-line p-3">
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search aria-hidden size={16} className="pointer-events-none absolute top-2.5 left-2.5 text-muted" />
              <input className="field pl-8" type="search" placeholder="AWB or name" aria-label="Search by AWB or name" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
            </div>
            <button className={`btn px-2.5 ${open || active ? "border-brand bg-brand-soft" : ""}`} aria-expanded={open} onClick={() => setOpen(!open)}><SlidersHorizontal aria-hidden size={16} />Filter{active > 0 && ` (${active})`}</button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {TABS.filter((t) => open || !t.more || state === t.id).map((t) => (
              <button key={t.id} aria-pressed={state === t.id} onClick={() => { setState(t.id); setPage(1); }}
                className={`rounded-full border px-2.5 py-1 text-[13px] ${state === t.id ? "border-brand bg-brand text-white" : "border-line hover:bg-canvas"}`}>
                {t.label}{t.count && metrics.data ? ` ${t.count(metrics.data)}` : ""}
              </button>
            ))}
          </div>
          {open && <div className="grid grid-cols-2 gap-1.5">
            <Pick label="Any reason" value={filters.reason} options={REASON} onChange={(reason) => set({ reason })} />
            <Pick label="Any language" value={filters.language} options={LANGUAGE} onChange={(language) => set({ language })} />
            <Pick label="Any brand" value={filters.brand} options={Object.fromEntries((brands.data ?? []).map((b) => [b.brand, b.brand]))} onChange={(brand) => set({ brand })} />
            <Pick label="Any source" value={filters.source} options={{ pilot: "Pilot", example: "Examples", demo: "Tried by hand", eval: "Automated tests" }} onChange={(source) => set({ source })} />
          </div>}
        </div>
        {state === "desk" && <p className="border-b border-line px-3 py-1.5 text-[13px] text-muted">Broken promises first, then repeat failures, then the highest value.</p>}
        <div className="min-h-0 flex-1 overflow-y-auto">
          {list.error && !list.data ? <Problem error={list.error} retry={() => list.refetch()} /> : null}
          {list.isPending && <p className="p-6 text-center text-muted">Loading shipments…</p>}
          {list.data?.rows.length === 0 && (
            <p className="p-6 text-center text-muted">{filtered ? "No shipments match these filters." : "No failed deliveries yet. They appear here when the TMS reports them."}</p>
          )}
          <ul>
            {list.data?.rows.map((r) => (
              <li key={r.id}>
                <button onClick={() => go(`/s/${r.id}`)} aria-current={r.id === id}
                  className={`grid w-full grid-cols-[36px_minmax(0,1fr)] gap-x-3 border-b border-line px-3 py-2.5 text-left ${r.id === id ? "bg-brand-soft" : "hover:bg-canvas"}`}>
                  <Picture row={r} />
                  <span className="min-w-0">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="truncate font-semibold">{r.customer}</span>
                    <span className="shrink-0 text-[13px] text-muted">{ago(r.updated_at)}</span>
                  </span>
                  <span className="block truncate text-[13px] text-muted">{r.brand} · {REASON[r.reason] ?? r.reason} · {LANGUAGE[r.language ?? ""] ?? "Language not known"}{r.source === "eval" ? " · Automated test" : r.source === "example" ? " · Example" : ""}</span>
                  {state === "desk" && <span className="block text-[13px]">{rupees(r.cod_amount)}{r.attempt_no >= 2 && <span className="font-medium text-bad"> · Failed {r.attempt_no} times</span>}</span>}
                  <span className="mt-0.5 block truncate text-[13px]"><State row={r} />{r.desk_reason && <span className="text-muted"> · {r.desk_reason}</span>}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <footer className="flex items-center justify-between gap-2 border-t border-line p-2 text-[13px] text-muted">
          <span>{list.data?.total.toLocaleString("en-IN") ?? "…"} {list.data?.total === 1 ? "shipment" : "shipments"}</span>
          {pages > 1 && (
            <span className="flex items-center gap-1">
              <button className="btn h-8 px-2" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page">‹</button>
              {page} of {pages}
              <button className="btn h-8 px-2" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page">›</button>
            </span>
          )}
        </footer>
        {state === "new" && (
          <div className="border-t border-line p-2">
            <button className="btn w-full" disabled={outreach.isPending} onClick={() => outreach.mutate()}>{outreach.isPending ? "Sending…" : "Message the 10 newest"}</button>
            {outreach.error && <p role="alert" className="mt-1 text-bad">{(outreach.error as Error).message}</p>}
          </div>
        )}
      </section>
      {id ? <ErrorBoundary key={id}><Workspace id={id} onBack={() => go("/")} /></ErrorBoundary> : (
        <Start m={metrics.data} first={state === "desk" ? list.data?.rows[0]?.id : undefined} open={(x) => go(`/s/${x}`)} show={setState} />
      )}
    </div>
  );
}

/** Why it failed, in the colour of where it stands now. */
function Picture({ row }: { row: Row }) {
  const Icon = REASON_ICON[row.reason] ?? Package;
  return <span aria-hidden className={`grid size-9 place-items-center rounded-full ${RING[stateOf(row).tone]}`}><Icon size={17} /></span>;
}

const HOW = [
  ["Open a case", "Red ones need a person. The most urgent is on top."],
  ["Read the chat", "Every Hindi and Tamil message is explained in English."],
  ["Fix it", "Take over and write, or book, change the address or return with one button. The customer is told in their language."],
];

/** The empty side of the desk answers the first question of the day: is there anything for me? */
function Start({ m, first, open, show }: { m?: Metrics; first?: string; open: (id: string) => void; show: (state: string) => void }) {
  if (!m) return <div className="hidden flex-1 lg:block" />;
  const n = m.needs_desk;
  const others: [string, number, string][] = [["with the assistant, waiting for the customer", m.waiting, "waiting"], ["taken over by a colleague", m.with_person, "human"], ["booked for a new delivery", m.rescued, "rescheduled"], ["going back to the seller", m.outcomes.rto ?? 0, "rto"]];
  return (
    <div className="hidden flex-1 overflow-y-auto p-10 lg:block">
      <h1 className="text-3xl font-bold">{n === 0 ? "Nothing needs you right now" : n === 1 ? "1 customer needs you" : `${n} customers need you`}</h1>
      {n > 0 ? (
        <>
          <p className="mt-1 text-lg text-muted">{rupees(m.needs_desk_value)} to collect on {n === 1 ? "that order" : "those orders"}.{m.broken_promises > 0 && <span className="font-medium text-bad"> {m.broken_promises} {m.broken_promises === 1 ? "was" : "were"} promised a delivery that did not come.</span>}</p>
          {first ? <button className="btn btn-main mt-5 h-10 px-4" onClick={() => open(first)}>Open the most urgent one</button> : <button className="btn btn-main mt-5 h-10 px-4" onClick={() => show("desk")}>Show them</button>}
        </>
      ) : <p className="mt-1 text-lg text-muted">The assistant has it. Cases it cannot settle appear here.</p>}
      <dl className="mt-10 grid max-w-3xl grid-cols-2 gap-3 xl:grid-cols-4">
        {([["Contacted", String(m.contacted)], ["Resolved", String(m.resolved)], ["Rescued", m.rescued_pct == null ? "–" : `${m.rescued_pct}%`], ["Time to resolve", m.median_minutes_to_resolve == null ? "–" : minutes(m.median_minutes_to_resolve)]] as const).map(([k, v]) => (
          <div key={k} className="card px-4 py-3"><dt className="text-[13px] text-muted">{k}</dt><dd className="text-2xl font-semibold">{v}</dd></div>
        ))}
      </dl>
      <h2 className="mt-8 font-semibold">How to help a customer</h2>
      <ol className="mt-2 grid max-w-3xl gap-3 xl:grid-cols-3">
        {HOW.map(([title, text], i) => (
          <li key={title} className="flex gap-3 rounded-lg bg-brand-soft p-3">
            <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-brand text-[13px] font-semibold text-white">{i + 1}</span>
            <span><span className="block font-medium">{title}</span><span className="text-[13px] text-muted">{text}</span></span>
          </li>
        ))}
      </ol>
      <ul className="mt-8 max-w-3xl border-t border-line">
        {others.map(([label, count, s]) => (
          <li key={s} className="border-b border-line"><button className="flex w-full items-baseline gap-3 py-2.5 text-left hover:bg-white" onClick={() => show(s)}><span className="w-12 text-right text-xl font-semibold tabular-nums">{count}</span><span>{label}</span></button></li>
        ))}
      </ul>
    </div>
  );
}

function Pick({ label, value, options, onChange }: { label: string; value: string; options: Record<string, string>; onChange: (v: string) => void }) {
  return (
    <select className="field h-8 px-1.5 text-[13px]" aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{label}</option>
      {Object.entries(options).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
    </select>
  );
}
