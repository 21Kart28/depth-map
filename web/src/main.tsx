import "./tokens.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { DemoApp } from "./demo/DemoApp";
import "@fontsource-variable/instrument-sans";
import "@fontsource-variable/instrument-sans/wght-italic.css";
import "./index.css";
import { useHash } from "./shell/address";

// The demo and the rest of the site are never on the page together: the demo must not read the
// session of whoever looks at it
function Page() {
  const [first] = useHash().split("/");
  // #therapist is where the demo was before
  return first === "demo" || first === "therapist" ? <DemoApp /> : <App />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
);
