import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Demo } from "./Demo";
import "@fontsource-variable/atkinson-hyperlegible-next";
import "./index.css";

// the journal, or at #therapist the demo with made-up people. Only one of them is on the page,
// because both draw a Map and the ids on a Map must not be there twice
function Page() {
  const [hash, setHash] = useState(location.hash);

  useEffect(() => {
    const changed = () => setHash(location.hash);
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);

  return hash === "#therapist" ? <Demo /> : <App />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
);
