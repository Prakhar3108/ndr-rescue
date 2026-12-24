export const REASON: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: "Not reachable", ADDRESS_ISSUE: "Address problem", FUTURE_DELIVERY_REQUESTED: "Asked for later",
  COD_NOT_READY: "Cash not ready", CUSTOMER_REFUSED: "Refused",
};
export const LANGUAGE: Record<string, string> = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
export const ACTION: Record<string, string> = { reattempt: "Book delivery", address: "Update address", prepaid: "Switch to online payment", rto: "Return to seller", opt_out: "Stop messages" };
export const OUTCOME: Record<string, string> = {
  rescheduled: "Delivery booked", rto: "Returning", opted_out: "Said STOP", closed_politely: "Closed politely", address_fixed: "Address fixed, no slot yet",
  prepaid: "Paying online, no slot yet", already_booked: "Already booked", replaced: "Replaced", open: "Still open", not_arrived: "Booked, but it did not come",
};
export const STATUS: Record<string, string> = { NDR: "Delivery failed, nothing booked", REATTEMPT_SCHEDULED: "Delivery booked", RTO_CONFIRMED: "Going back to the seller" };
export const SLOTS = ["morning", "afternoon", "evening"];

type Tone = "good" | "warn" | "bad" | "quiet";
export function stateOf(row: { status: string; outcome: string | null; assigned_to?: string | null; group?: string | null }): { text: string; tone: Tone; icon: string } {
  if (row.status === "new" && row.group === "holdout") return { text: "Hold-out group: call as today", tone: "warn", icon: "☎" };
  if (row.status === "desk") return { text: "Needs the desk", tone: "bad", icon: "!" };
  if (row.status === "human") return { text: row.assigned_to ? `With ${row.assigned_to}` : "With a person", tone: "warn", icon: "●" };
  if (row.status === "opted_out") return { text: "Said STOP", tone: "quiet", icon: "⊘" };
  if (row.outcome === "rescheduled" || row.outcome === "already_booked") return { text: "Delivery booked", tone: "good", icon: "✓" };
  if (row.outcome === "rto") return { text: "Returning", tone: "quiet", icon: "↩" };
  if (row.status === "waiting") return { text: row.outcome ? OUTCOME[row.outcome] ?? "Waiting" : "Waiting for customer", tone: "quiet", icon: "…" };
  if (row.status === "new") return { text: "Not contacted", tone: "quiet", icon: "○" };
  return { text: row.outcome ? OUTCOME[row.outcome] ?? "Closed" : "Closed", tone: "quiet", icon: "–" };
}

const EVENT: Record<string, string> = {
  DELIVERY_FAILED: "Delivery failed", NDR_RECEIVED: "Received from the TMS", CONVERSATION_STARTED: "First message sent", NOT_CONTACTED: "Not contacted",
  CUSTOMER_REPLIED: "Customer replied", UNDERSTOOD: "Assistant read the reply", PINCODE_CHECKED: "Pincode checked", PINCODE_CHECK_FAILED: "Pincode check failed",
  LLM_SKIPPED: "Kept from the AI provider", WRITE_REQUESTED: "Writing to the TMS", WRITE_RETRIED: "TMS failed, retried safely", WRITE_CONFIRMED: "TMS confirmed",
  WRITE_REJECTED: "TMS refused", WRITE_PENDING: "TMS did not answer, still trying", WRITE_HELD: "Held back, not written", WRITE_NOT_NEEDED: "Already so in the TMS", OUTCOME: "Outcome", REMINDER_SENT: "Reminder sent",
  HANDED_TO_DESK: "Handed to the desk", TAKEN_OVER: "Taken over", RELEASED: "Given back to the assistant", OPTED_OUT: "Customer said STOP",
  NOTE: "Note", CLAIMED_NO_VISIT: "Customer says nobody came", ARRIVAL_ASKED: "Asked whether the parcel came", ARRIVED: "Customer says it arrived",
  NOT_ARRIVED: "Customer says it did not arrive",
};
const UNDERSTOOD: Record<string, string> = {
  wants_delivery: "wants it", wants_return: "wants a return", keeps_parcel: "did not refuse it", not_ordered: "did not order it", opt_out: "wants no more messages", wants_prepaid: "wants to pay online",
  cash_ready: "will pay cash", asks_concession: "wants a discount", wants_human: "wants a person", abusive: "is upset", off_topic: "talks about something else", no_visit: "nobody came", day_too_far: "later than we can book",
  day_past: "a day that is over", anytime: "any time", address_wrong: "the address is wrong", address_fine: "the address is right", arrived: "it arrived", used_llm: "read with AI",
};
const PARTS: Record<string, string> = { line1: "house and street", bad_pincode: "an invalid pincode" };
const ASKS: Record<string, string> = { order: "asks which order it is", amount: "asks what it costs", who: "asks who we are", status: "asks where it is" };
function understood(d: Record<string, unknown>): string {
  return Object.entries(d).flatMap(([k, v]) => {
    if (!v || ["next", "message", "bad_product", "return_why"].includes(k) || (k === "complaint" && d.no_visit)) return [];
    if (k === "dispute") return [d.bad_product ? "the parcel is damaged" : "has it already, or has paid"];
    if (k === "day") return [day(String(v))];
    if (k === "question") return [ASKS[String(v)] ?? String(v)];
    if (Array.isArray(v)) return [`gave ${v.map((x) => PARTS[x] ?? x).join(", ")}`];
    return [v === true ? UNDERSTOOD[k] ?? k.replaceAll("_", " ") : String(v)];
  }).join(" · ");
}
export const HELD: Record<string, string> = {
  BOOKED_ELSEWHERE: "Someone else booked it meanwhile", RETURNED_ELSEWHERE: "Someone else confirmed a return", SLOT_PASSED: "The slot was over before the TMS came back",
  REPLACED: "The customer chose something else", STATUS_CHANGED: "The shipment has a new status",
};
export const eventTitle = (kind: string) => EVENT[kind] ?? kind;

export function eventDetail(kind: string, d: Record<string, unknown>): string {
  const s = (k: string) => (d[k] == null ? "" : String(d[k]));
  switch (kind) {
    case "DELIVERY_FAILED": return `${REASON[s("reason")] ?? s("reason")}. ${s("remark")}. Attempt ${s("attempt")}`;
    case "CONVERSATION_STARTED": return `In ${LANGUAGE[s("language")] ?? s("language")}`;
    case "PINCODE_CHECKED": return d.serviceable ? "We deliver there" : "We do not deliver there";
    case "OUTCOME": return OUTCOME[s("outcome")] ?? s("outcome");
    case "WRITE_REQUESTED": case "WRITE_CONFIRMED": case "WRITE_NOT_NEEDED": return describeWrite(s("action"), d);
    case "WRITE_HELD": return `${ACTION[s("action")]}. ${d.code === "BOOKED_ELSEWHERE" ? `Someone else booked ${day(s("date"))}, ${s("slot")}` : HELD[s("code")] ?? s("code")}`;
    case "WRITE_RETRIED": return `${ACTION[s("action")]}: ${(d.failures as string[]).length} failed ${(d.failures as string[]).length === 1 ? "try" : "tries"}, same key reused`;
    case "WRITE_REJECTED": return `${ACTION[s("action")]}: ${s("code")}`;
    case "WRITE_PENDING": return ACTION[s("action")] ?? "";
    case "UNDERSTOOD": return understood(d) || "nothing usable";
    case "ARRIVAL_ASKED": return `Booked for ${day(s("date"))}, ${s("slot")}`;
    case "NOTE": return s("text");
    default: return s("reason") || s("why");
  }
}
export function describeWrite(action: string, p: Record<string, unknown>): string {
  if (action === "reattempt") return `Delivery on ${day(String(p.date))}, ${p.slot}`;
  if (action === "address") return `Address: ${[p.line1, p.landmark, p.pincode].filter(Boolean).join(", ")}`;
  return ACTION[action] ?? action;
}

export const rupees = (n: number, digits = 0) => `₹${n.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
export const time = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
export const dayTime = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
export const day = (iso: string) => new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
export function ago(iso: string): string {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  return m < 1 ? "now" : m < 60 ? `${m} min` : m < 1440 ? `${Math.round(m / 60)} h` : `${Math.round(m / 1440)} d`;
}
export function minutes(m: number): string {
  return m < 1 ? "under 1 min" : m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`;
}
/** Today to 3 days ahead in IST, without Sundays: what the TMS accepts. */
export function bookableDays(): string[] {
  const ist = new Date(Date.now() + 330 * 60000);
  return [0, 1, 2, 3].map((i) => new Date(ist.getTime() + i * 86400000)).filter((d) => d.getUTCDay() !== 0).map((d) => d.toISOString().slice(0, 10));
}
