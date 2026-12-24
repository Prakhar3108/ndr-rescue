import type { Write } from "../api";
import { dayTime } from "../labels";
import { English } from "./English";

/** Why a write happened, in the customer's own words. For the day somebody asks "who told you to come on Friday?" */
export function Why({ write }: { write: Write }) {
  if (!write.why) return <p className="text-muted">Done by {write.actor} from this console, {dayTime(write.at)}.</p>;
  const steps: [string, string | null][] = [["Customer asked", write.why.asked], ["We read back", write.why.read_back], ["Customer answered", write.why.answer]];
  return (
    <dl className="space-y-1.5">
      {steps.map(([who, text]) => text && <div key={who}><dt className="text-[12px] font-medium text-muted">{who}</dt><dd className="break-words whitespace-pre-wrap">“{text}”{text === write.why?.read_back && <English text={write.why.english} />}</dd></div>)}
      <div><dt className="text-[12px] font-medium text-muted">TMS</dt><dd>{write.status === "confirmed" ? `Confirmed ${dayTime(write.at)}, ${write.attempts} ${write.attempts === 1 ? "try" : "tries"}` : `Not confirmed (${write.error ?? "still trying"})`}</dd></div>
    </dl>
  );
}
