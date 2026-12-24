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
      <div className="bg-brand pb-32 text-white">
        <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
          <span className="text-lg"><Logo size={34} /></span>
          <button className="btn border-white/30 bg-transparent text-white hover:bg-white/10" disabled={enter.isPending} onClick={() => enter.mutate("/")}>Open the desk</button>
        </header>
        <div className="mx-auto max-w-6xl px-4 pt-8 pb-10">
          <h1 className="max-w-3xl text-4xl leading-[1.1] font-bold text-balance md:text-5xl">A failed delivery is a conversation that never happened.</h1>
          <p className="mt-4 max-w-2xl text-lg text-white/80">NDR Rescue has that conversation on chat, in the customer's language, and books the result in the courier's system. Be the customer, and watch every step it takes.</p>
          {enter.error && <p role="alert" className="mt-3">{(enter.error as Error).message}</p>}
        </div>
      </div>
      <main className="mx-auto -mt-32 max-w-6xl px-4 pb-10">
        <Demo deskLink={(id) => enter.mutate(`/s/${id}`)} />
        <dl className="mt-10 grid gap-6 md:grid-cols-3">
          {FACTS.map(([big, text]) => <div key={big} className="border-t-2 border-brand pt-3"><dt className="text-2xl font-bold">{big}</dt><dd className="mt-1 text-muted">{text}</dd></div>)}
        </dl>
        <p className="mt-10 text-[13px] text-muted">A pilot for Dellivery on sandbox data. Nothing here reaches a real customer or a real courier.</p>
      </main>
    </div>
  );
}
