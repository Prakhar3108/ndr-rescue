import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type Behind, type TmsShipment } from "../api";
import { REASON, STATUS, day, eventDetail, eventTitle, time } from "../labels";
import { Dots } from "./English";
import { Phone } from "./Phone";
import { REASON_ICON } from "./reasons";

/** Things worth trying, depending on what the assistant has just asked. Short answers come in the language of the chat. */
const ANSWERS: Record<string, Record<string, string[]>> = {
  confirm: { en: ["yes", "no, in the afternoon"], hinglish: ["haan", "nahi, dopahar ko"], hi: ["हाँ", "नहीं, दोपहर को"], ta: ["ஆம்", "இல்லை, மதியம்"] },
  confirm_rto: { en: ["yes", "no, don't send it back"], hinglish: ["haan", "nahi, wapas mat bhejo"], hi: ["हाँ", "नहीं, वापस मत भेजिए"], ta: ["ஆம்", "வேண்டாம், திருப்பி அனுப்பாதீங்க"] },
  arrival: { en: ["yes, got it", "no, nobody came"], hinglish: ["haan mil gaya", "nahi, koi nahi aaya"], hi: ["हाँ, मिल गया", "नहीं, कोई नहीं आया"], ta: ["ஆம், கிடைத்தது", "இல்லை, யாரும் வரவில்லை"] },
};
const IDEAS: Record<string, [say: string, means?: string][]> = {
  when: [["Tomorrow evening, please"], ["Come on Sunday"], ["kal nahi, parso shaam ko", "not tomorrow, the evening after"], ["நாளை காலை வாங்க", "come tomorrow morning"]],
  day: [["parso", "the day after tomorrow"], ["நாளை", "tomorrow"], ["Sunday"]],
  slot: [["evening"], ["subah 10 baje", "10 in the morning"], ["மாலை", "evening"]],
  address: [["Flat 302, Shanti Apartments, near SBI ATM, 560038"], ["मकान नंबर 12, गांधी नगर, शिव मंदिर के सामने, 800012", "House 12, Gandhi Nagar, opposite the Shiv temple, 800012"]],
  house: [["Flat 302, Shanti Apartments"]], landmark: [["near SBI ATM"], ["no landmark"]], pincode: [["560038"], ["999999", "does not exist"]],
  payment: [["Send me a payment link"], ["UPI link bhej do", "send me a UPI link"], ["पैसे तैयार हैं, कल सुबह आइए", "the cash is ready, come tomorrow morning"]],
  choice: [["I did not refuse it! Bring it tomorrow evening"], ["Give me 20% off and I will take it"], ["Wrong colour, take it back"]],
  change: [["the slot, morning please"]], booked: [["Actually, make it the morning"], ["Which order is this?"], ["thank you!"], ["STOP"]],
};
const REASONS = [
  ["CUSTOMER_NOT_REACHABLE", "Nobody opened the door"], ["ADDRESS_ISSUE", "Courier did not find it"], ["FUTURE_DELIVERY_REQUESTED", "Wants another day"],
  ["COD_NOT_READY", "Could pay online"], ["CUSTOMER_REFUSED", "Not taken at the door"],
] as const;
const LANGUAGES = [["en", "English"], ["hi", "हिंदी"], ["ta", "தமிழ்"]] as const;
const OBVIOUS = ["NDR_RECEIVED", "CUSTOMER_REPLIED", "OUTCOME"]; // the visitor just did it, or the next line says it

/** Tap what went wrong, answer as the customer, and watch what the system does. */
export function Demo({ deskLink }: { deskLink?: (shipmentId: string) => void }) {
  const [pick, setPick] = useState({ reason_code: "", language: "en" });
  const start = useMutation({ mutationFn: (what: typeof pick) => api<{ chat_token: string }>("/demo/start", what) });
  const choose = (patch: Partial<typeof pick>) => { const next = { ...pick, ...patch }; setPick(next); if (next.reason_code) start.mutate(next); };
  const token = start.data?.chat_token;
  const behind = useQuery({ queryKey: ["behind", token], enabled: !!token, queryFn: () => api<Behind>(`/demo/${token}`), refetchInterval: 1500 });
  const { stage = "", language = "en", english } = behind.data ?? {};
  const answers = ANSWERS[stage]?.[language]?.map((say, i) => ({ say, means: language === "en" ? undefined : ANSWERS[stage]!.en![i] }));
  const phone = useRef<HTMLDivElement>(null);
  const busy = start.isPending;
  useEffect(() => { if (busy && window.innerWidth < 1024) phone.current?.scrollIntoView({ block: "start" }); }, [busy]);

  return (
    <div className="grid gap-4 lg:grid-cols-[264px_minmax(320px,390px)_minmax(0,1fr)]">
      <section aria-label="Start a chat" className="card self-start p-4">
        <p className="label">Customer's language</p>
        <div className="mb-4 grid grid-cols-3 gap-1.5">
          {LANGUAGES.map(([k, v]) => <button key={k} type="button" aria-pressed={pick.language === k} disabled={busy} onClick={() => choose({ language: k })} className={`rounded-md border py-1 ${pick.language === k ? "border-brand bg-brand font-medium text-white" : "border-line hover:bg-canvas"}`}>{v}</button>)}
        </div>
        <h2 className="font-semibold">Why did the delivery fail?</h2>
        <p className="mb-2 text-[13px] text-muted">{token ? "Tap one to start again." : "Tap one to start the chat."}</p>
        <div className="space-y-1.5">
          {REASONS.map(([k, what]) => { const Icon = REASON_ICON[k]!, on = pick.reason_code === k; return (
            <button key={k} type="button" aria-pressed={on} disabled={busy} onClick={() => choose({ reason_code: k })}
              className={`group flex w-full items-center gap-3 rounded-lg border px-2.5 py-1.5 text-left ${on ? "border-brand bg-brand-soft" : "border-line hover:border-accent hover:bg-canvas"}`}>
              <span aria-hidden className={`grid size-8 shrink-0 place-items-center rounded-full ${on ? "bg-brand text-white" : "bg-canvas text-brand"}`}><Icon size={16} /></span>
              <span className="flex-1 leading-tight"><span className="block font-medium">{REASON[k]}</span><span className="text-[13px] text-muted">{what}</span></span>
              <ChevronRight aria-hidden size={16} className="text-muted group-hover:text-accent" />
            </button>
          ); })}
        </div>
        {start.error && <p role="alert" className="mt-2 text-bad">{(start.error as Error).message}</p>}
      </section>

      <div ref={phone} className={`h-[560px] scroll-mt-3 overflow-hidden rounded-xl border border-line bg-chat ${FITS} ${token || busy ? "" : "hidden lg:block"}`}>
        {token ? <Phone key={token} token={token} english={english} ideas={answers ?? IDEAS[stage]?.map(([say, means]) => ({ say, means })) ?? []} /> : busy ? <Connecting /> : <Example />}
      </div>

      <div className={`card flex min-w-0 flex-col ${FITS}`}>
        {token && behind.data ? <BehindTheChat token={token} b={behind.data} deskLink={deskLink} /> : (
          <div className="overflow-y-auto p-5">
            <h2 className="font-semibold">Behind the chat</h2>
            <p className="text-[13px] text-muted">What happens in the example, and what you will see live.</p>
            <ol className="mt-4">
              {STEPS.map(([title, text], i) => (
                <li key={title} className="relative flex gap-3 pb-4 last:pb-0">
                  {i < STEPS.length - 1 && <span aria-hidden className="absolute top-7 bottom-0 left-3 w-px bg-line" />}
                  <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-brand text-[13px] font-semibold text-white">{i + 1}</span>
                  <span><span className="block font-medium">{title}</span><span className="text-muted">{text}</span></span>
                </li>
              ))}
            </ol>
          </div>
        )}
      </div>
    </div>
  );
}

const FITS = "lg:h-[max(440px,min(600px,calc(100dvh-230px)))]"; // the whole demo fits on a laptop screen, without scrolling

function Connecting() {
  return (
    <div role="status" className="grid h-full place-items-center p-8 text-center">
      <div><Dots /><p className="mt-3 font-medium">A delivery has just failed in the courier's system.</p><p className="mt-1 text-muted">The assistant is writing to the customer…</p></div>
    </div>
  );
}

const STEPS = [
  ["Read the message", "“kal nahi, parso” means the day after tomorrow. Rules read it. AI helps only when they are unsure, and never sees an address."],
  ["Read it back", "Nothing happens before the customer says yes."],
  ["Look, then write once", "If someone else changed the shipment meanwhile, it stops and asks again."],
  ["Check, then say done", "Lost answers are retried with the same key, so the courier never gets two bookings."],
];
const EXAMPLE: ["me" | "them", string][] = [
  ["them", "Hi Asha! We came to deliver your Wakefit order, but could not reach you. When should we come again?"], ["me", "kal nahi, parso shaam ko aana"],
  ["them", "Please check kijiye:\n🚚 Delivery: Shukravaar, shaam\nKya yeh sahi hai?"], ["me", "haan"], ["them", "Ho gaya ✅ Hum Shukravaar shaam ko deliver karenge."],
];

/** A finished conversation, so that the page explains itself before anything is pressed. */
function Example() {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 bg-brand px-4 py-2.5 text-white">
        <span aria-hidden className="grid size-9 place-items-center rounded-full bg-white/20 font-semibold">D</span>
        <div className="flex-1"><p className="font-semibold">Dellivery</p><p className="text-[13px] text-white/75">About your Wakefit order</p></div>
        <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-[13px]">Example</span>
      </div>
      <div className="flex-1 space-y-2 overflow-hidden p-3">
        {EXAMPLE.map(([who, text]) => <p key={text} className={`w-fit max-w-[85%] rounded-lg px-3 py-2 whitespace-pre-line shadow-sm ${who === "me" ? "ml-auto bg-mine" : "bg-white"}`}>{text}</p>)}
      </div>
      <p className="bg-canvas px-4 py-3 text-center text-muted">Your turn: <span className="font-medium text-ink">tap a reason on the left</span>, then answer as you like.</p>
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
        {deskLink ? <button className="text-data hover:underline" onClick={() => deskLink(b.shipment_id)}>Open it on the ops desk</button> : <span className="text-[13px] text-muted">AWB {b.awb}</span>}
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
        <p className="text-[13px] font-medium text-muted">The courier's system (TMS) says</p>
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
          <button className={`btn h-8 px-2.5 text-[13px] ${b.armed ? "border-bad bg-white text-bad" : ""}`} aria-pressed={b.armed} disabled={make.isPending} onClick={() => make.mutate("lose-answer")}>{b.armed ? "✕ Its next answer will be lost" : "Lose the courier system's next answer"}</button>
          <button className="btn h-8 px-2.5 text-[13px]" disabled={make.isPending || b.status !== "waiting"} onClick={() => make.mutate("silence")}>{b.reminded ? "Stay silent for another hour" : "Stay silent for an hour"}</button>
          <button className="btn h-8 px-2.5 text-[13px]" disabled={make.isPending || !b.booked} onClick={() => make.mutate("after-slot")}>Jump to after the delivery</button>
        </div>
        <p className="text-[13px] text-muted" role="status">{make.error ? (make.error as Error).message : b.armed ? "Now confirm something. The courier's system will do it, but we will not hear back. Watch it recover without booking twice." : "Real systems lose answers, and real customers go quiet. Try it."}</p>
      </div>
    </>
  );
}

const dot = (kind: string) => (/CONFIRMED|ARRIVED$/.test(kind) && kind !== "NOT_ARRIVED" ? "bg-good" : /REJECTED|PENDING|RETRIED|HELD|DESK|FAILED|NOT_ARRIVED/.test(kind) ? "bg-bad" : "bg-line");
