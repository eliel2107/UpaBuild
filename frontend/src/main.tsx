import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/archivo/wdth.css";
import "@fontsource-variable/archivo/wdth-italic.css";
import "./estilo.css";
import "./janelinha.css";
import { App } from "./App";
import { Janelinha } from "./Janelinha";
import { aplicarTema } from "./Ajustes";

aplicarTema();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {new URLSearchParams(location.search).has("janelinha") ? <Janelinha /> : <App />}
  </StrictMode>,
);
