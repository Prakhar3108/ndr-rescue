import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type Detail, type TmsShipment } from "../api";
import { HELD, LANGUAGE, REASON, SLOTS, bookableDays, day, dayTime, describeWrite, eventDetail, eventTitle, rupees, time } from "../labels";
import { English, EnglishSwitch, useEnglish } from "./English";
import { Problem, State } from "./State";
import { Why } from "./Why";

export function Workspace({ id, onBack }: { id: string; onBack: () => void }) {
  const client = useQueryClient();
  const detail = useQuery({ queryKey: ["shipment", id], queryFn: () => api<Detail>(`/shipments/${id}`), refetchInterval: 2500 });
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => api<{ status?: string; code?: string; duplicate?: boolean }>(path, body ?? {}),
    onSettled: () => client.invalidateQueries(),
  });
  const [inEnglish, flip] = useEnglish();
  if (detail.error && !detail.data) return <div className="flex-1"><Problem error={detail.error} retry={() => detail.refetch()} /></div>;
  if (!detail.data) return <p className="flex-1 p-8 text-center text-muted">Loading…</p>;
  const s = detail.data;
  const conv = `/conversations/${s.conversation_id}`;

  return (
    <div className="flex min-w-0 flex-1 flex-col overflow-y-auto xl:flex-row xl:overflow-hidden">
      <section aria-label="Conversation" className="flex min-h-[70dvh] min-w-0 flex-1 flex-col xl:min-h-0">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-white px-4 py-2.5">
          <button className="btn h-8 px-2 lg:hidden" onClick={onBack} aria-label="Back to the list">‹</button>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold">{s.customer}</h1>
            <p className="truncate text-[13px]"><State row={s} />{s.desk_reason && <span className="text-muted"> · {s.desk_reason}</span>}</p>
          </div>
          {s.messages.some((m) => m.english) && <EnglishSwitch on={inEnglish} flip={flip} className={inEnglish ? "border-brand bg-brand-soft" : "border-line hover:bg-canvas"} />}
          {!s.conversation_id && s.status === "new" && (
            <button className="btn btn-main" disabled={act.isPending} onClick={() => act.mutate({ path: `/shipments/${s.id}/contact` })}>{act.isPending ? "Sending…" : "Send first message"}</button>
          )}
          {s.conversation_id && s.status === "human" && <button className="btn" disabled={act.isPending} onClick={() => act.mutate({ path: `${conv}/release` })}>Give back to assistant</button>}
          {s.source === "example" && <span className="rounded-full bg-canvas px-2.5 py-1 text-[13px] text-muted">Example customer</span>}
          {s.source === "eval" && <span className="rounded-full bg-canvas px-2.5 py-1 text-[13px] text-muted">Automated test, read only</span>}
          {s.conversation_id && s.source !== "eval" && s.status !== "human" && s.status !== "opted_out" && (
            <button className="btn btn-main" disabled={act.isPending} onClick={() => act.mutate({ path: `${conv}/takeover` })}>Take over</button>
          )}
        </div>
        {act.error && <p role="alert" className="border-b border-line bg-white px-4 py-2 text-bad">{(act.error as Error).message}</p>}
        <Messages detail={s} inEnglish={inEnglish} />
        <Composer detail={s} busy={act.isPending} takeOver={() => act.mutate({ path: `${conv}/takeover` })} send={(text) => act.mutateAsync({ path: `${conv}/messages`, body: { text } })} />
      </section>
      <aside aria-label="Shipment" className="w-full shrink-0 border-line bg-white xl:w-[360px] xl:overflow-y-auto xl:border-l">
        <Facts s={s} />
        {s.conversation_id && s.source !== "eval" && s.status !== "opted_out" && <Actions s={s} busy={act.isPending} run={(body) => act.mutateAsync({ path: `${conv}/write`, body })} />}
        <Records s={s} />
      </aside>
    </div>
  );
}

function Messages({ detail, inEnglish }: { detail: Detail; inEnglish: boolean }) {
  const understood = new Map(detail.timeline.filter((e) => e.kind === "UNDERSTOOD").map((e) => [e.detail.message, eventDetail(e.kind, e.detail)]));
  const box = useRef<HTMLDivElement>(null);
  const count = detail.messages.length;
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }); }, [count]);
  return (
    <div ref={box} className="min-h-0 flex-1 space-y-2 overflow-y-auto bg-chat p-4" aria-live="polite">
      {count === 0 && <p className="mt-10 text-center text-muted">{detail.status === "opted_out" ? "This customer said STOP earlier, so nothing was sent." : "No messages yet."}</p>}
      {detail.messages.map((m) => (
        <div key={m.id} className={`flex ${m.sender === "customer" ? "justify-start" : "justify-end"}`}>
          <div className={`max-w-[80%] rounded-lg px-3 py-2 shadow-sm ${m.sender === "customer" ? "bg-white" : "bg-mine"}`}>
            {m.sender !== "customer" && <p className="text-[12px] font-semibold text-muted">{m.sender === "human" ? m.author : "Assistant"}</p>}
            <p className="break-words whitespace-pre-wrap">{m.text}</p>
            {inEnglish && <English text={m.english} />}
            {m.sender === "customer" && understood.has(m.id) && <English text={`Understood: ${understood.get(m.id)}`} />}
            <p className="mt-0.5 text-right text-[11px] text-muted">{time(m.at)}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

function Composer({ detail, busy, send, takeOver }: { detail: Detail; busy: boolean; send: (text: string) => Promise<unknown>; takeOver: () => void }) {
  const [text, setText] = useState("");
  const quick = useQuery({ queryKey: ["quick", detail.conversation_id, detail.language], enabled: detail.status === "human", staleTime: 60000,
    queryFn: () => api<{ label: string; text: string }[]>(`/conversations/${detail.conversation_id}/quick-replies`) });
  if (!detail.conversation_id) return null;
  if (detail.status !== "human")
    return (
      <p className="border-t border-line bg-white px-4 py-3 text-muted">
        {detail.status === "opted_out" ? "Nobody can message this customer any more." : detail.source === "eval" ? "This is an automated test. You can read it, but not step in." : (
          <>{detail.status === "desk" ? "The customer is waiting for a person." : "The assistant is handling this."} <button className="font-medium text-data hover:underline" disabled={busy} onClick={takeOver}>{detail.status === "desk" ? "Take over to reply" : "Take over to write yourself"}</button></>
        )}
      </p>
    );
  const submit = () => { if (text.trim()) send(text).then(() => setText(""), () => undefined); };
  return (
    <form className="border-t border-line bg-white p-3" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <p className="mb-1.5 text-[13px] text-muted">You are writing now, and the assistant stays quiet. Start with a ready-made reply in {LANGUAGE[detail.language ?? "en"]}, or write your own.</p>
      <div className="mb-2 flex flex-wrap gap-1.5" aria-label={`Ready-made replies in ${LANGUAGE[detail.language ?? "en"]}`}>
        {quick.data?.map((r) => <button key={r.label} type="button" title={r.text} onClick={() => setText(r.text)} className="rounded-full border border-line px-2.5 py-0.5 text-[13px] hover:bg-canvas">{r.label}</button>)}
      </div>
      <div className="flex items-end gap-2">
      <textarea className="field h-auto min-h-9 flex-1 resize-none py-1.5" rows={2} aria-label="Message to the customer" placeholder={`Write in ${LANGUAGE[detail.language ?? "en"]}`} value={text}
        onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }} />
      <button className="btn btn-main" disabled={busy || !text.trim()}>Send</button>
      </div>
    </form>
  );
}

function Facts({ s }: { s: Detail }) {
  const decided = s.writes.filter((w) => w.status === "confirmed" && (w.action === "reattempt" || w.action === "rto")).pop();
  const rows: [string, string][] = [
    ["AWB", s.awb], ["Order", `${s.brand}: ${s.items.map((i) => i.name).join(", ")}`], ["To collect", `${rupees(s.cod_amount)} · ${s.payment_mode === "COD" ? "cash" : "online link sent"}`],
    ["Failed because", `${REASON[s.reason] ?? s.reason}. ${s.remark}`], ["Phone", s.phone],
    ["Address", [s.address.line1, s.address.landmark, s.address.city, s.address.pincode].filter(Boolean).join(", ")],
    ["Next delivery", s.booked ? `${day(s.booked.date)}, ${s.booked.slot}` : "Not booked"], ["Cost so far", rupees(s.cost_inr, 2)],
  ];
  return (
    <div className="border-b border-line p-4">
      <dl className="grid grid-cols-[104px_1fr] gap-x-3 gap-y-1.5">
        {rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-[13px] text-muted">{k}</dt><dd className="break-words">{v}</dd></div>)}
      </dl>
      {decided && (
        <details className="mt-3 rounded-md bg-brand-soft px-3 py-2">
          <summary className="font-medium">{decided.action === "rto" ? "Why is it going back?" : "Why was it booked like this?"}</summary>
          <div className="mt-2"><Why write={decided} /></div>
        </details>
      )}
    </div>
  );
}

function Actions({ s, busy, run }: { s: Detail; busy: boolean; run: (body: object) => Promise<{ status?: string; code?: string; duplicate?: boolean }> }) {
  const days = bookableDays();
  const [open, setOpen] = useState("");
  const [note, setNote] = useState("");
  const [slot, setSlot] = useState({ date: days[1] ?? days[0]!, slot: "morning" });
  const current = () => ({ line1: s.address.line1 ?? "", landmark: s.address.landmark ?? "", pincode: s.address.pincode ?? "" });
  const [address, setAddress] = useState(current);
  const go = (body: object) => run(body).then((r) => {
    setNote(r.duplicate ? "It was already like this in the TMS, so nothing was written and nobody was messaged." : r.status === "confirmed" ? "The TMS confirmed it, and the customer was told." : r.status === "pending" ? "The TMS did not answer. We keep trying with the same key." : `The TMS refused: ${r.code}`);
    setOpen("");
  }, () => setNote(""));
  const tab = (id: string, label: string) => <button className={`btn h-8 px-2.5 text-[13px] ${open === id ? "border-brand bg-brand-soft" : ""}`} aria-expanded={open === id} onClick={() => { setOpen(open === id ? "" : id); setNote(""); if (id === "address") setAddress(current()); }}>{label}</button>;

  return (
    <div className="border-b border-line p-4">
      <h2 className="mb-2 font-semibold">Fix it yourself</h2>
      <div className="flex flex-wrap gap-1.5">{tab("book", "Book delivery")}{tab("address", "Change address")}{tab("pay", "Send payment link")}{tab("rto", "Return")}</div>
      {open === "book" && (
        <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); go({ action: "reattempt", ...slot }); }}>
          <select className="field" aria-label="Day" value={slot.date} onChange={(e) => setSlot({ ...slot, date: e.target.value })}>{days.map((d) => <option key={d} value={d}>{day(d)}</option>)}</select>
          <select className="field" aria-label="Slot" value={slot.slot} onChange={(e) => setSlot({ ...slot, slot: e.target.value })}>{SLOTS.map((x) => <option key={x}>{x}</option>)}</select>
          <button className="btn btn-main" disabled={busy}>Book</button>
        </form>
      )}
      {open === "address" && (
        <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); go({ action: "address", ...address }); }}>
          <input className="field" aria-label="House and street" placeholder="House and street" required minLength={5} value={address.line1} onChange={(e) => setAddress({ ...address, line1: e.target.value })} />
          <div className="flex gap-2">
            <input className="field" aria-label="Landmark" placeholder="Landmark" value={address.landmark} onChange={(e) => setAddress({ ...address, landmark: e.target.value })} />
            <input className="field" aria-label="Pincode" placeholder="Pincode" required pattern="[1-9][0-9]{5}" title="6 digits" inputMode="numeric" value={address.pincode} onChange={(e) => setAddress({ ...address, pincode: e.target.value })} />
          </div>
          <button className="btn btn-main" disabled={busy}>Save address</button>
        </form>
      )}
      {open === "pay" && <Confirm text={`Switch to online payment and send the customer a link for ${rupees(s.cod_amount)}?`} label="Send link" busy={busy} onYes={() => go({ action: "prepaid" })} />}
      {open === "rto" && <Confirm text="Send this parcel back to the seller? The assistant cannot undo this." label="Return parcel" busy={busy} onYes={() => go({ action: "rto" })} />}
      {busy && open && <p className="mt-2 text-muted">Waiting for the TMS…</p>}
      {note && <p role="status" className="mt-2">{note}</p>}
    </div>
  );
}

function Confirm({ text, label, busy, onYes }: { text: string; label: string; busy: boolean; onYes: () => void }) {
  return <div className="mt-3"><p className="mb-2">{text}</p><button className="btn btn-main" disabled={busy} onClick={onYes}>{label}</button></div>;
}

function Records({ s }: { s: Detail }) {
  const [tab, setTab] = useState<"timeline" | "tms" | "ai">("timeline");
  const tabs = [["timeline", "Timeline"], ["tms", "TMS record"], ["ai", "Sent to AI"]] as const;
  return (
    <div className="p-4">
      <div role="tablist" className="mb-3 flex gap-4 border-b border-line">
        {tabs.map(([k, label]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`-mb-px border-b-2 pb-1.5 font-medium ${tab === k ? "border-brand" : "border-transparent text-muted hover:text-ink"}`}>{label}</button>)}
      </div>
      {tab === "timeline" && <AddNote id={s.id} />}
      {tab === "timeline" && (
        <ol className="space-y-3 border-l-2 border-line pl-4">
          {s.timeline.map((e) => (
            <li key={e.id} className="relative">
              <span aria-hidden className={`absolute top-1.5 -left-[21px] size-2 rounded-full ${e.kind === "WRITE_CONFIRMED" ? "bg-good" : /REJECTED|PENDING|DESK|FAILED/.test(e.kind) ? "bg-bad" : "bg-muted"}`} />
              <p className="font-medium">{eventTitle(e.kind)}</p>
              {eventDetail(e.kind, e.detail) && <p className="text-[13px] break-words">{eventDetail(e.kind, e.detail)}</p>}
              <p className="text-[12px] text-muted">{dayTime(e.at)} · {e.actor}</p>
            </li>
          ))}
        </ol>
      )}
      {tab === "tms" && <Tms s={s} />}
      {tab === "ai" && (
        <div className="space-y-3">
          <p className="text-muted">Exactly what left our server, with private details masked. Messages that contain an address are never sent.</p>
          {s.llm_calls.length === 0 && <p>Nothing was sent. Our own rules understood every message.</p>}
          {s.llm_calls.map((c, i) => (
            <div key={i} className="rounded-md bg-canvas p-2.5">
              <p className="break-words">“{c.sent}”</p>
              <p className="mt-1 font-mono text-[12px] break-words text-muted">{c.ok ? JSON.stringify(c.got) : "No answer, so the rules decided"}</p>
              <p className="mt-1 text-[12px] text-muted">{c.model} · {c.ms} ms · {rupees(c.cost_inr, 4)}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function AddNote({ id }: { id: string }) {
  const client = useQueryClient();
  const [text, setText] = useState("");
  const add = useMutation({ mutationFn: () => api(`/shipments/${id}/notes`, { text }), onSuccess: () => { setText(""); void client.invalidateQueries({ queryKey: ["shipment", id] }); } });
  return (
    <form className="mb-4" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add.mutate(); }}>
      <div className="flex gap-2">
        <input className="field" aria-label="Note for colleagues" placeholder="Note for colleagues" maxLength={500} value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn" disabled={add.isPending || !text.trim()}>Add</button>
      </div>
      {add.error && <p role="alert" className="mt-1 text-bad">{(add.error as Error).message}</p>}
    </form>
  );
}

function Tms({ s }: { s: Detail }) {
  const live = useQuery({ queryKey: ["tms", s.id, s.writes.length], queryFn: () => api<TmsShipment>(`/shipments/${s.id}/tms`), staleTime: 30000 });
  return (
    <div className="space-y-4">
      <div>
        <div className="mb-1 flex items-center justify-between"><h3 className="font-semibold">What the TMS says now</h3><button className="text-data hover:underline" onClick={() => live.refetch()}>Refresh</button></div>
        {live.isPending && <p className="text-muted">Asking the TMS…</p>}
        {live.error && <p className="text-bad">{(live.error as Error).message}</p>}
        {live.data && (
          <>
            <p>{live.data.status.replaceAll("_", " ")}{live.data.next_attempt && `: ${day(live.data.next_attempt.date)}, ${live.data.next_attempt.slot}`}{live.data.opted_out && " · opted out"}</p>
            <ul className="mt-2 space-y-1 text-[13px]">{live.data.timeline.map((e, i) => <li key={i}><span className="text-muted">{dayTime(e.at)}</span> {e.event.replaceAll("_", " ").toLowerCase()} <span className="break-words text-muted">{e.detail}</span></li>)}</ul>
          </>
        )}
      </div>
      <div>
        <h3 className="mb-1 font-semibold">What we wrote</h3>
        {s.writes.length === 0 && <p className="text-muted">Nothing yet.</p>}
        <ul className="space-y-2">
          {s.writes.map((w) => (
            <li key={w.key} className="rounded-md bg-canvas p-2.5">
              <p className="font-medium">{describeWrite(w.action, w.payload)}</p>
              <p className="text-[13px]">{w.status === "confirmed" ? "✓ Confirmed" : w.status === "pending" ? "… Still trying" : w.status === "held" ? `– Not written: ${HELD[w.error ?? ""] ?? w.error}` : `! Refused: ${w.error}`} · {w.attempts} {w.attempts === 1 ? "try" : "tries"} · by {w.actor}</p>
              <p className="mt-0.5 truncate font-mono text-[11px] text-muted" title={w.key}>{w.key}</p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
