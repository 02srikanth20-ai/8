import { useEffect, useState } from "react";
import { api } from "./api/endpoints.js";

export default function App() {
  const [status, setStatus] = useState("Connecting...");

  useEffect(() => {
    api
      .health()
      .then((r) => setStatus(`API: ${r.status}, database: ${r.database}`))
      .catch((e) => setStatus(e.message));
  }, []);

  return <p>{status}</p>;
}
