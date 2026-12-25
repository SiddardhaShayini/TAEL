import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { applyAppearanceToDocument, loadStoredAppearance } from "./lib/appearance";
import "./index.css";

applyAppearanceToDocument(loadStoredAppearance());

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
