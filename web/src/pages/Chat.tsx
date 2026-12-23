import { useParams } from "react-router-dom";
import { Phone } from "../components/Phone";

export function Chat() {
  const { token = "" } = useParams();
  return <div className="mx-auto h-dvh max-w-lg"><Phone token={token} /></div>;
}
