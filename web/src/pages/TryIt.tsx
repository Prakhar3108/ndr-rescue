import { useNavigate } from "react-router-dom";
import { Demo } from "../components/Demo";

export function TryIt() {
  const go = useNavigate();
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl p-4 md:p-8">
        <h1 className="text-xl font-semibold">Try it as a customer</h1>
        <p className="mt-1 mb-5 max-w-prose text-muted">This makes a new failed delivery in the TMS sandbox and opens its chat. What you agree is really written back.</p>
        <Demo deskLink={(id) => go(`/s/${id}`)} />
      </div>
    </div>
  );
}
