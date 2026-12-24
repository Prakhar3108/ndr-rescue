export interface Row {
  id: string; awb: string; brand: string; reason: string; customer: string; city: string | null; cod_amount: number; attempt_no: number;
  attempted_at: string; conversation_id: string | null; status: string; outcome: string | null; stage: string | null;
  language: string | null; desk_reason: string | null; assigned_to: string | null; source: string; updated_at: string; group: "assistant" | "holdout" | null;
}
export interface Write {
  action: string; payload: Record<string, unknown>; status: string; attempts: number; error: string | null; actor: string; key: string; at: string;
  why: { asked: string | null; read_back: string | null; english: string | null; answer: string } | null;
}
export interface TimelineEvent { id: number; kind: string; detail: Record<string, unknown>; actor: string; at: string }
export interface Behind {
  awb: string; shipment_id: string; status: string; stage: string; language: string; outcome: string | null; reminded: boolean; booked: boolean; armed: boolean;
  english: Record<string, string>; // message id -> the same reply in English
  timeline: TimelineEvent[]; writes: Write[];
}
export interface Slot { date: string; slot: string }
export interface Address { line1?: string; landmark?: string | null; city?: string; pincode?: string }
export interface Detail extends Row {
  remark: string; payment_mode: string; address: Address; items: { name: string; qty: number }[]; phone: string;
  chat_token: string | null; booked: Slot | null; cost_inr: number;
  messages: { id: number; sender: "customer" | "agent" | "human"; author: string | null; text: string; english: string | null; at: string }[];
  timeline: TimelineEvent[]; writes: Write[];
  llm_calls: { model: string; sent: string; got: unknown; ok: boolean; cost_inr: number; ms: number; at: string }[];
}
export interface TmsShipment {
  status: string; payment_mode: string; address: Address; next_attempt: Slot | null; opted_out: boolean;
  timeline: { at: string; event: string; detail: string }[];
}
export interface Metrics {
  ndrs_known: number; examples: number; contacted: number; replied: number; resolved: number; rescued: number; rescued_pct: number | null;
  fixed_waiting_for_slot: number; median_minutes_to_resolve: number | null; needs_desk: number; with_person: number; waiting: number;
  outcomes: Record<string, number>; languages: Record<string, number>;
  by_reason: Record<string, { contacted: number; rescued: number; returned: number; desk: number }>;
  return_reasons: Record<string, number>; claimed_no_visit: number; claimed_no_visit_by_city: Record<string, number>;
  cost_inr: number; cost_per_rescue_inr: number | null; reminders: number; llm_messages: number;
  writes_confirmed: number; writes_retried: number; writes_pending: number; needs_desk_value: number; broken_promises: number;
  arrival: { asked: number; yes: number; no: number }; groups: Record<"assistant" | "holdout", { shipments: number; booked: number; returned: number }>;
}
export interface Brand { brand: string; tone: string; allowed_actions: string[]; languages: string[]; contact_from_hour: number; contact_until_hour: number; ask_if_arrived: boolean }
export interface EvalSet { total: number; passed: number; accuracy_pct: number; breakdown: Record<string, { total: number; passed: number }> }
export interface EvalReport { llm?: string; samples?: EvalSet; hard?: EvalSet; heldout?: EvalSet; heldout2?: EvalSet; heldout3?: EvalSet; heldout4?: EvalSet; heldout5?: EvalSet }
export interface ChatView { brand: string; opted_out: boolean; messages: { id: number; from: "me" | "them"; human: boolean; text: string; at: string }[] }

const TOKEN = "ndr-token", NAME = "ndr-name";
export const session = {
  token: () => localStorage.getItem(TOKEN),
  name: () => localStorage.getItem(NAME) ?? "",
  save(token: string, name: string) { localStorage.setItem(TOKEN, token); localStorage.setItem(NAME, name); },
  clear() { localStorage.removeItem(TOKEN); localStorage.removeItem(NAME); },
};

export async function api<T>(path: string, body?: unknown, method = body === undefined ? "GET" : "POST"): Promise<T> {
  const token = session.token();
  const res = await fetch(`/api${path}`, {
    method,
    headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(token && { Authorization: `Bearer ${token}` }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => { throw new Error("No connection to the server. Check your network and try again."); });
  if (res.status === 401 && path !== "/login") {
    session.clear();
    window.dispatchEvent(new Event("signed-out"));
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That did not work. Check the fields and try again.");
  return data as T;
}
