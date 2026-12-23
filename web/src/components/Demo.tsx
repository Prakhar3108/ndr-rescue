import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type Behind, type TmsShipment } from "../api";
import { REASON, STATUS, day, eventDetail, eventTitle, time } from "../labels";
import { Phone } from "./Phone";

/** Things worth trying, depending on what the assistant has just asked. Short answers come in the language of the chat. */
const ANSWERS: Record<string, Record<string, string[]>> = {
  confirm: { en: ["yes", "no, in the afternoon"], hinglish: ["haan", "nahi, dopahar ko"], hi: ["हाँ", "नहीं, दोपहर को"], ta: ["ஆம்", "இல்லை, மதியம்"] },
  confirm_rto: { en: ["yes", "no, don't send it back"], hinglish: ["haan", "nahi, wapas mat bhejo"], hi: ["हाँ", "नहीं, वापस मत भेजिए"], ta: ["ஆம்", "வேண்டாம், திருப்பி அனுப்பாதீங்க"] },
  arrival: { en: ["yes, got it", "no, nobody came"], hinglish: ["haan mil gaya", "nahi, koi nahi aaya"], hi: ["हाँ, मिल गया", "नहीं, कोई नहीं आया"], ta: ["ஆம், கிடைத்தது", "இல்லை, யாரும் வரவில்லை"] },
};
const IDEAS: Record<string, string[]> = {
  when: ["kal nahi, parso shaam ko aana", "Nobody came today! Send it tomorrow evening", "நாளை காலை வாருங்கள்", "Come on Sunday"],
  day: ["parso", "நாளை", "Sunday"],
  slot: ["evening", "subah 10 baje", "மாலை"],
  address: ["Flat 302, Shanti Apartments, near SBI ATM, 560038", "मकान नंबर 12, गांधी नगर, शिव मंदिर के सामने, 800012"],
  house: ["Flat 302, Shanti Apartments"], landmark: ["near SBI ATM", "no landmark"], pincode: ["560038", "999999"],
  payment: ["UPI link bhej do", "पैसे तैयार हैं, कल सुबह आइए"],
  choice: ["I did not refuse it! Bring it tomorrow evening", "Give me 20% off and I will take it", "Wrong colour, take it back"],
  change: ["the slot, morning please"], booked: ["thank you!", "Which order is this?", "STOP"],
};
const REASONS = Object.entries(REASON);
const OBVIOUS = ["NDR_RECEIVED", "CUSTOMER_REPLIED", "OUTCOME"]; // the visitor just did it, or the next line says it

/** Play the customer on the left, watch what the system does on the right. */
export function Demo({ deskLink }: { deskLink?: (shipmentId: string) => void }) {
  const [form, setForm] = useState({ reason_code: "CUSTOMER_NOT_REACHABLE", language: "" });
  const start = useMutation({ mutationFn: () => api<{ chat_token: string }>("/demo/start", { ...form, language: form.language || null }) });
  const token = start.data?.chat_token;
  const behind = useQuery({ queryKey: ["behind", token], enabled: !!token, queryFn: () => api<Behind>(`/demo/${token}`), refetchInterval: 1500 });
  const { stage = "", language = "en" } = behind.data ?? {};
  const phone = useRef<HTMLDivElement>(null);
  useEffect(() => { if (token && window.innerWidth < 1024) phone.current?.scrollIntoView({ block: "start" }); }, [token]);

  return (
    <div className="grid gap-4 lg:grid-cols-[232px_minmax(320px,380px)_minmax(0,1fr)]">
      <form className="card self-start p-4" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
        <fieldset>
          <legend className="mb-1.5 font-semibold">The delivery failed because</legend>
          {REASONS.map(([k, v]) => (
            <label key={k} className={`-mx-2 flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 ${form.reason_code === k ? "bg-brand-soft font-medium" : "hover:bg-canvas"}`}>
              <input type="radio" name="reason" className="accent-brand" checked={form.reason_code === k} onChange={() => setForm({ ...form, reason_code: k })} />{v}
            </label>
          ))}
        </fieldset>
        <label className="label mt-3" htmlFor="demo-language">Customer's language</label>
        <select id="demo-language" className="field" value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
          <option value="">Not known yet</option><option value="en">English</option><option value="hi">हिंदी</option><option value="ta">தமிழ்</option>
        </select>
        <button className="btn btn-main mt-4 w-full" disabled={start.isPending}>{start.isPending ? "Calling the TMS…" : token ? "Start another" : "Start the chat"}</button>
        {start.error && <p role="alert" className="mt-2 text-bad">{(start.error as Error).message}</p>}
      </form>

      <div ref={phone} className={`h-[560px] scroll-mt-3 overflow-hidden rounded-xl border border-line bg-chat ${token ? "" : "hidden lg:block"}`}>
        {token ? <Phone key={token} token={token} ideas={ANSWERS[stage]?.[language] ?? IDEAS[stage] ?? []} /> : (
          <div className="grid h-full place-items-center p-8 text-center text-muted">
            <p>You are the customer.<br />Pick why the delivery failed and start the chat.<br />Answer in English, हिंदी, Hinglish or தமிழ்.</p>
          </div>
        )}
      </div>

      <div className="card flex min-w-0 flex-col lg:h-[560px]">
        {token && behind.data ? <BehindTheChat token={token} b={behind.data} deskLink={deskLink} /> : (
          <div className="p-5">
            <h2 className="font-semibold">Behind the chat</h2>
            <ol className="mt-3 space-y-2.5 text-muted">
              {["Rules read your message. AI helps only when they are unsure, and never sees an address.", "The assistant reads the plan back and waits for your yes.",
                "It looks at the shipment again, then writes to the courier's system once.", "It checks that the change is really there before it says “done”."].map((t, i) => (
                <li key={t} className="flex gap-3"><span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-soft text-[13px] font-semibold text-brand">{i + 1}</span>{t}</li>
              ))}
            </ol>
          </div>
        )}
      </div>
    </div>
  );
}

function BehindTheChat({ token, b, deskLink }: { token: string; b: Behind; deskLink?: (shipmentId: string) => void }) {
  const client = useQueryClient();
  const box = useRef<HTMLOListElement>(null);
  const settled = b.writes.filter((w) => w.status === "confirmed").length;
  const tms = useQuery({ queryKey: ["demo-tms", token, settled], queryFn: () => api<TmsShipment>(`/demo/${token}/tms`), staleTime: Infinity });
  const make = useMutation({ mutationFn: (what: string) => api(`/demo/${token}/${what}`, {}), onSettled: () => client.invalidateQueries({ queryKey: ["behind", token] }) });
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }); }, [b.timeline.length, settled, tms.data]);
  const did = Object.entries((tms.data?.timeline ?? []).filter((e) => e.event !== "DELIVERY_FAILED").reduce<Record<string, number>>((n, e) => ({ ...n, [e.event]: (n[e.event] ?? 0) + 1 }), {}));

  return (
    <>
      <div className="flex items-baseline justify-between gap-2 border-b border-line px-4 py-2.5">
        <h2 className="font-semibold">Behind the chat</h2>
        {deskLink ? <button className="text-data hover:underline" onClick={() => deskLink(b.shipment_id)}>Open it on the desk</button> : <span className="text-[13px] text-muted">AWB {b.awb}</span>}
      </div>
      <ol ref={box} className="max-h-72 min-h-0 flex-1 space-y-1.5 overflow-y-auto p-4 lg:max-h-none" aria-live="polite">
        {b.timeline.filter((e) => !OBVIOUS.includes(e.kind)).map((e) => (
          <li key={e.id} className="grid grid-cols-[14px_1fr_auto] items-baseline gap-2">
            <span aria-hidden className={`size-2 rounded-full ${dot(e.kind)}`} />
            <span className="min-w-0"><span className="font-medium">{eventTitle(e.kind)}</span>{eventDetail(e.kind, e.detail) && <span className="break-words text-muted"> · {eventDetail(e.kind, e.detail)}</span>}</span>
            <span className="text-[12px] text-muted">{time(e.at)}</span>
          </li>
        ))}
      </ol>
      <div className="border-t border-line px-4 py-2.5">
        <p className="text-[13px] font-medium text-muted">The courier's system says</p>
        {tms.data ? (
          <>
            <p className="font-medium">{STATUS[tms.data.status] ?? tms.data.status}{tms.data.status === "REATTEMPT_SCHEDULED" && tms.data.next_attempt && `: ${day(tms.data.next_attempt.date)}, ${tms.data.next_attempt.slot}`}</p>
            {did.length > 0 && <p className="text-[13px] text-muted">Its own record: {did.map(([k, n]) => `${k.replaceAll("_", " ").toLowerCase()} × ${n}`).join(", ")}</p>}
          </>
        ) : <p className="text-muted">{tms.error ? (tms.error as Error).message : "Asking…"}</p>}
      </div>
      <div className="space-y-1.5 border-t border-line bg-canvas px-4 py-3">
        <p className="text-[13px] font-medium text-muted">Make it harder</p>
        <div className="flex flex-wrap gap-1.5">
          <button className={`btn h-8 px-2.5 text-[13px] ${b.armed ? "border-bad bg-white text-bad" : ""}`} aria-pressed={b.armed} disabled={make.isPending} onClick={() => make.mutate("lose-answer")}>{b.armed ? "✕ Its next answer will be lost" : "Lose the TMS's next answer"}</button>
          <button className="btn h-8 px-2.5 text-[13px]" disabled={make.isPending || b.status !== "waiting"} onClick={() => make.mutate("silence")}>{b.reminded ? "Stay silent for another hour" : "Stay silent for an hour"}</button>
          <button className="btn h-8 px-2.5 text-[13px]" disabled={make.isPending || !b.booked} onClick={() => make.mutate("after-slot")}>Jump past the delivery slot</button>
        </div>
        <p className="text-[13px] text-muted" role="status">{make.error ? (make.error as Error).message : b.armed ? "Now confirm something. The TMS will do it, but we will not hear back. Watch it recover without booking twice." : "Real couriers' systems fail, and real customers go quiet."}</p>
      </div>
    </>
  );
}

const dot = (kind: string) => (/CONFIRMED|ARRIVED$/.test(kind) && kind !== "NOT_ARRIVED" ? "bg-good" : /REJECTED|PENDING|RETRIED|HELD|DESK|FAILED|NOT_ARRIVED/.test(kind) ? "bg-bad" : "bg-line");
