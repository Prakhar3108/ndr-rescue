import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, session } from "../api";
import { Demo } from "../components/Demo";
import { Logo } from "../components/Logo";

const FACTS = [
  ["87%", "of the 2,000 failed deliveries in the pilot data have a cause that a short chat can fix."],
  ["Once", "is how often each decision is written, even when 40% of the courier system's calls fail."],
  ["About ₹1", "in messages per rescued parcel, if one customer in five is saved. The client's limit is ₹10."],
];

/** The public front page. It does not describe the product, it is the product. */
export function Welcome({ password, onDone }: { password: string; onDone: () => void }) {
  const go = useNavigate();
  const enter = useMutation({
    mutationFn: (_to: string) => api<{ token: string; name: string }>("/login", { name: "Guest", password }),
    onSuccess: (r, to) => { session.save(r.token, r.name); onDone(); if (to !== "/") go(to); },
  });
  return (
    <div className="min-h-dvh">
      <div className="bg-brand pb-28 text-white">
        <header className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
          <span className="text-lg"><Logo size={32} /></span>
          <button className="btn border-white/30 bg-transparent text-white hover:bg-white/10" disabled={enter.isPending} onClick={() => enter.mutate("/")}>{enter.isPending ? "Opening…" : "Open the ops desk"}</button>
        </header>
        <div className="mx-auto max-w-6xl px-4 pt-3 pb-6">
          <h1 className="text-3xl leading-tight font-bold text-balance lg:text-[34px]">A failed delivery is a conversation that never happened.</h1>
          <p className="mt-1.5 text-lg text-white/80">Play the customer. The assistant answers in your language and books the result in the courier's system.</p>
          {enter.error && <p role="alert" className="mt-3">{(enter.error as Error).message}</p>}
        </div>
      </div>
      <main className="mx-auto -mt-28 max-w-6xl px-4 pb-10">
        <Demo deskLink={(id) => enter.mutate(`/s/${id}`)} />
        <dl className="mt-10 grid gap-6 md:grid-cols-3">
          {FACTS.map(([big, text]) => <div key={big} className="border-t-2 border-brand pt-3"><dt className="text-2xl font-bold">{big}</dt><dd className="mt-1 text-muted">{text}</dd></div>)}
        </dl>
        <p className="mt-10 text-[13px] text-muted">A pilot for Dellivery on sandbox data. Nothing here reaches a real customer or a real courier. <a className="text-data hover:underline" href="https://github.com/Prakhar3108/ndr-rescue" target="_blank" rel="noreferrer">Code and design notes</a></p>
      </main>
    </div>
  );
}
