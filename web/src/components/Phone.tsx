import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type ChatView } from "../api";
import { time } from "../labels";

/** The customer's screen. WhatsApp-like on purpose: that is the channel this stands in for. */
export function Phone({ token, ideas = [] }: { token: string; ideas?: string[] }) {
  const client = useQueryClient();
  const chat = useQuery({ queryKey: ["chat", token], queryFn: () => api<ChatView>(`/chat/${token}`), refetchInterval: 2500 });
  const [text, setText] = useState("");
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState("");
  const attempt = useRef({ text: "", id: "" });
  const box = useRef<HTMLDivElement>(null);
  const count = (chat.data?.messages.length ?? 0) + (sending ? 1 : 0);
  const shown = ideas.join("|"); // the suggestions take room, so the newest message would slip out of sight
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }); }, [count, shown]);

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
      await client.invalidateQueries({ queryKey: ["chat", token] });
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
        <div><p className="font-semibold">Dellivery</p><p className="text-[13px] text-white/75">{sending ? "typing…" : chat.data ? `About your ${chat.data.brand} order` : " "}</p></div>
      </div>
      <div ref={box} className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3" aria-live="polite">
        {chat.data?.messages.map((m) => (
          <div key={m.id} className={`flex ${m.from === "me" ? "justify-end" : "justify-start"}`}>
            <div className={`${bubble} ${m.from === "me" ? "bg-mine" : "bg-white"}`}>
              <Linked text={m.text} />
              <p className="mt-0.5 text-right text-[11px] text-muted">{time(m.at)}</p>
            </div>
          </div>
        ))}
        {sending && <div className="flex justify-end"><div className={`${bubble} bg-mine opacity-70`}><p className="break-words whitespace-pre-wrap">{sending}</p></div></div>}
      </div>
      {error && <p role="alert" className="bg-white px-4 py-2 text-bad">{error}</p>}
      {ideas.length > 0 && !sending && (
        <div className="flex flex-wrap justify-end gap-1.5 px-3 pb-2" aria-label="Things you could answer">
          {ideas.map((t) => <button key={t} onClick={() => void send(t)} className="rounded-full border border-brand/30 bg-white px-3 py-1 text-[13px] text-brand hover:bg-brand-soft">{t}</button>)}
        </div>
      )}
      <form className="flex gap-2 bg-canvas p-2" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <input className="field h-11 rounded-full px-4 text-base" aria-label="Your message" placeholder="Message" value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} />
        <button className="btn btn-main h-11 rounded-full px-5" disabled={!text.trim() || !!sending}>Send</button>
      </form>
    </div>
  );
}

function Linked({ text }: { text: string }) {
  return <p className="break-words whitespace-pre-wrap">{text.split(/(https?:\/\/\S+)/).map((part, i) => (i % 2 ? <a key={i} className="text-data underline" href={part} target="_blank" rel="noreferrer">{part}</a> : part))}</p>;
}
