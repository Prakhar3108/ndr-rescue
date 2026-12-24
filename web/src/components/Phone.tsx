import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type ChatView } from "../api";
import { time } from "../labels";
import { Dots, English, EnglishSwitch, useEnglish } from "./English";

/** The customer's screen. WhatsApp-like on purpose: that is the channel this stands in for. */
export function Phone({ token, ideas = [], english }: { token: string; ideas?: { say: string; means?: string }[]; english?: Record<string, string> }) {
  const client = useQueryClient();
  const chat = useQuery({ queryKey: ["chat", token], queryFn: () => api<ChatView>(`/chat/${token}`), refetchInterval: 2500 });
  const [text, setText] = useState("");
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [inEnglish, flip] = useEnglish();
  const attempt = useRef({ text: "", id: "" });
  const box = useRef<HTMLDivElement>(null);
  const count = (chat.data?.messages.length ?? 0) + (sending ? 1 : 0);
  const shown = ideas.map((i) => i.say).join("|") + Object.keys(english ?? {}).length + inEnglish; // these take room, so the newest message would slip out of sight
  useEffect(() => { // to the end, but a long last message is read from its beginning
    const last = box.current?.lastElementChild as HTMLElement | null;
    if (last) box.current!.scrollTo({ top: last.offsetTop - box.current!.offsetTop - 12 });
  }, [count, shown]);

  async function send(said = text) {
    const body = said.trim();
    if (!body || sending) return;
    setSending(body);
    setText("");
    setError("");
    // Same text again after an error is the same message: the server must be able to tell
    if (attempt.current.text !== body) attempt.current = { text: body, id: crypto.randomUUID() };
    try {
      await api(`/chat/${token}/messages`, { text: body, client_id: attempt.current.id });
      attempt.current = { text: "", id: "" };
      await Promise.all(["chat", "behind"].map((k) => client.invalidateQueries({ queryKey: [k, token] })));
    } catch (e) {
      setError((e as Error).message);
      setText(body);
    } finally {
      setSending(null);
    }
  }

  if (chat.error && !chat.data) return <p role="alert" className="p-8 text-center text-bad">{(chat.error as Error).message}</p>;
  const bubble = "max-w-[85%] rounded-lg px-3 py-2 shadow-sm";
  return (
    <div className="flex h-full flex-col overflow-hidden bg-chat">
      <div className="flex items-center gap-3 bg-brand px-4 py-2.5 text-white">
        <span aria-hidden className="grid size-9 place-items-center rounded-full bg-white/20 font-semibold">D</span>
        <div className="min-w-0 flex-1"><p className="font-semibold">Dellivery</p><p className="truncate text-[13px] text-white/75">{sending ? "typing…" : chat.data ? `About your ${chat.data.brand} order` : " "}</p></div>
        {english && Object.keys(english).length > 0 && <EnglishSwitch on={inEnglish} flip={flip} className="border-white/30 hover:bg-white/10" />}
      </div>
      <div ref={box} className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3" aria-live="polite">
        {chat.data?.messages.map((m) => (
          <div key={m.id} className={`flex ${m.from === "me" ? "justify-end" : "justify-start"}`}>
            <div className={`${bubble} ${m.from === "me" ? "bg-mine" : "bg-white"}`}>
              <Linked text={m.text} />
              {inEnglish && <English text={english?.[m.id]} />}
              <p className="mt-0.5 text-right text-[11px] text-muted">{time(m.at)}</p>
            </div>
          </div>
        ))}
        {sending && <div className="flex justify-end"><div className={`${bubble} bg-mine opacity-70`}><p className="break-words whitespace-pre-wrap">{sending}</p></div></div>}
        {sending && <div className="flex justify-start"><div className={`${bubble} bg-white py-3`}><Dots /></div></div>}
      </div>
      {error && <p role="alert" className="bg-white px-4 py-2 text-bad">{error}</p>}
      {ideas.length > 0 && !sending && (
        <div className="px-3 pb-2 text-right">
          <p className="mb-1 text-[12px] text-muted">Tap an answer, or write your own</p>
          <div className="flex flex-wrap justify-end gap-1.5">
            {ideas.map(({ say, means }) => (
              <button key={say} onClick={() => void send(say)} className="rounded-2xl border border-brand/30 bg-white px-3 py-1 text-left text-[13px] leading-tight text-brand hover:bg-brand-soft">
                {say}{means && <span className="block text-[11px] text-muted">{means}</span>}
              </button>
            ))}
          </div>
        </div>
      )}
      <form className="flex gap-2 bg-canvas p-2" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <input className="field h-11 rounded-full px-4 text-base" aria-label="Your message" placeholder="Write in any language" autoFocus={ideas.length > 0 && matchMedia("(pointer: fine)").matches} value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} />
        <button className="btn btn-main h-11 rounded-full px-5" disabled={!text.trim() || !!sending}>Send</button>
      </form>
    </div>
  );
}

function Linked({ text }: { text: string }) {
  return <p className="break-words whitespace-pre-wrap">{text.split(/(https?:\/\/\S+)/).map((part, i) => (i % 2 ? <a key={i} className="text-data underline" href={part} target="_blank" rel="noreferrer">{part}</a> : part))}</p>;
}
