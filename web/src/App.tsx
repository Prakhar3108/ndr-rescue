import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { NavLink, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { api, session } from "./api";
import { Logo } from "./components/Logo";
import { ErrorBoundary } from "./components/State";
import { Brands } from "./pages/Brands";
import { Chat } from "./pages/Chat";
import { Desk } from "./pages/Desk";
import { Login } from "./pages/Login";
import { Numbers } from "./pages/Numbers";
import { TryIt } from "./pages/TryIt";
import { Welcome } from "./pages/Welcome";

export function App() {
  const [signedIn, setSignedIn] = useState(() => !!session.token());
  const info = useQuery({ queryKey: ["login-info"], staleTime: Infinity, queryFn: () => api<{ demo: boolean; demo_password: string | null }>("/login-info") });
  const enter = () => setSignedIn(true);
  useEffect(() => {
    const out = () => setSignedIn(false);
    window.addEventListener("signed-out", out);
    return () => window.removeEventListener("signed-out", out);
  }, []);

  return (
    <Routes>
      <Route path="/c/:token" element={<Chat />} />
      {signedIn ? (
        <Route element={<Shell demo={!!info.data?.demo} />}>
          <Route path="/" element={<Desk />} />
          <Route path="/s/:id" element={<Desk />} />
          <Route path="/numbers" element={<Numbers />} />
          <Route path="/brands" element={<Brands />} />
          {info.data?.demo && <Route path="/try" element={<TryIt />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      ) : (
        <>
          {info.data?.demo && <Route path="/" element={<Welcome password={info.data.demo_password ?? ""} onDone={enter} />} />}
          <Route path="*" element={info.isPending ? null : <Login demoPassword={info.data?.demo_password} onDone={enter} />} />
        </>
      )}
    </Routes>
  );
}

function Shell({ demo }: { demo: boolean }) {
  const { pathname } = useLocation();
  const page = pathname.startsWith("/s/") ? "/" : pathname; // opening a case keeps the list as it is: filter, search and place
  const link = ({ isActive }: { isActive: boolean }) =>
    `rounded-md px-3 py-1.5 font-medium whitespace-nowrap ${isActive ? "bg-white/15 text-white" : "text-white/75 hover:text-white"}`;
  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-4 bg-brand px-4 py-2 text-white">
        <span className="hidden text-base sm:block"><Logo size={26} /></span>
        <nav className="flex min-w-0 gap-1 overflow-x-auto [scrollbar-width:none]" aria-label="Main">
          <NavLink to="/" className={link} end>Ops desk</NavLink>
          <NavLink to="/numbers" className={link}>Metrics</NavLink>
          <NavLink to="/brands" className={link}>Brand settings</NavLink>
          {demo && <NavLink to="/try" className={link}>Try as a customer</NavLink>}
        </nav>
        <span className="ml-auto hidden text-white/75 md:block">{session.name()}</span>
        <button className="whitespace-nowrap text-white/75 hover:text-white" onClick={() => { session.clear(); window.dispatchEvent(new Event("signed-out")); }}>Sign out</button>
      </header>
      <main className="min-h-0 flex-1"><ErrorBoundary key={page}><Outlet /></ErrorBoundary></main>
    </div>
  );
}
