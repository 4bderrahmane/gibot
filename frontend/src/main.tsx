import "@fontsource-variable/bricolage-grotesque/index.css";
import "@fontsource/caudex/latin-700.css";
import "@fontsource/caveat/latin-500.css";
import "./fonts.css";
import "./styles.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
