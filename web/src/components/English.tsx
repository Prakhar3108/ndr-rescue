import { Languages } from "lucide-react";
import { useState } from "react";

const KEY = "ndr-english";

/** The meaning of a Hindi, Hinglish or Tamil message for people who cannot read it. On by default, and remembered. */
export function useEnglish(): [boolean, () => void] {
  const [on, setOn] = useState(() => localStorage.getItem(KEY) !== "off");
  return [on, () => { localStorage.setItem(KEY, on ? "off" : "on"); setOn(!on); }];
}

export function EnglishSwitch({ on, flip, className = "" }: { on: boolean; flip: () => void; className?: string }) {
  return (
    <button type="button" aria-pressed={on} onClick={flip} title="Show what each message means in English"
      className={`inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-[13px] font-medium ${className}`}>
      <Languages aria-hidden size={15} />{on ? "English on" : "English off"}
    </button>
  );
}

export function English({ text }: { text?: string | null }) {
  return text ? <p lang="en" className="mt-1.5 border-t border-black/10 pt-1.5 text-[13px] break-words whitespace-pre-wrap text-muted">{text}</p> : null;
}

/** Three dots while somebody is writing. */
export function Dots() {
  return <span aria-hidden className="inline-flex gap-1">{[0, 150, 300].map((ms) => <span key={ms} className="size-2 animate-bounce rounded-full bg-muted/60 motion-reduce:animate-none" style={{ animationDelay: `${ms}ms` }} />)}</span>;
}
