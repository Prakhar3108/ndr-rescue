import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Phone } from "../components/Phone";
import { REASON } from "../labels";

const IDEAS: Record<string, string[]> = {
  CUSTOMER_NOT_REACHABLE: ["kal nahi, parso shaam ko aana", "Come on Sunday morning", "நாளை மாலை வாருங்கள்", "STOP"],
  ADDRESS_ISSUE: ["Flat 302, Shanti Apartments, near SBI ATM, 999999", "मकान नंबर 12, गांधी नगर, शिव मंदिर के सामने, 800012"],
  FUTURE_DELIVERY_REQUESTED: ["शुक्रवार को दोपहर में", "next week"],
  COD_NOT_READY: ["UPI link bhej do", "Cash ready rakhunga, kal subah aa jao"],
  CUSTOMER_REFUSED: ["Give me 20% off and I will take it", "I never ordered this", "no wait, my brother ordered it"],
};

export function TryIt() {
  const [form, setForm] = useState({ reason_code: "CUSTOMER_NOT_REACHABLE", language: "", customer_name: "Asha Demo" });
  const start = useMutation({ mutationFn: () => api<{ chat_token: string; shipment_id: string; awb: string }>("/demo/ndr", { ...form, language: form.language || null }) });
  return (
    <div className="mx-auto grid h-full max-w-5xl gap-6 overflow-y-auto p-4 md:grid-cols-[1fr_400px] md:p-8">
      <div>
        <h1 className="text-xl font-semibold">Try it as a customer</h1>
        <p className="mt-1 max-w-prose text-muted">This makes a new failed delivery in the TMS sandbox and opens its chat. What you agree in the chat is written back to the sandbox.</p>
        <form className="card mt-5 max-w-md space-y-3 p-4" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
          <div><label className="label" htmlFor="reason">Why delivery failed</label>
            <select id="reason" className="field" value={form.reason_code} onChange={(e) => setForm({ ...form, reason_code: e.target.value })}>{Object.entries(REASON).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
          <div><label className="label" htmlFor="lang">Language on file</label>
            <select id="lang" className="field" value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}><option value="">Not known</option><option value="en">English</option><option value="hi">Hindi</option><option value="ta">Tamil</option></select></div>
          <div><label className="label" htmlFor="cname">Customer name</label>
            <input id="cname" className="field" required maxLength={60} value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} /></div>
          {start.error && <p role="alert" className="text-bad">{(start.error as Error).message}</p>}
          <button className="btn btn-main" disabled={start.isPending}>{start.isPending ? "Opening…" : start.data ? "Start another chat" : "Start chat"}</button>
        </form>
        <h2 className="mt-6 font-semibold">Things to try</h2>
        <ul className="mt-1 list-disc space-y-0.5 pl-5">{IDEAS[form.reason_code]!.map((t) => <li key={t}>{t}</li>)}</ul>
        {start.data && <p className="mt-5"><Link className="text-data underline" to={`/s/${start.data.shipment_id}`}>See this shipment on the desk</Link></p>}
      </div>
      <div className="h-[600px] overflow-hidden rounded-2xl border border-line bg-white md:sticky md:top-0">
        {start.data ? <Phone key={start.data.chat_token} token={start.data.chat_token} /> : <p className="grid h-full place-items-center p-8 text-center text-muted">The chat opens here.</p>}
      </div>
    </div>
  );
}
