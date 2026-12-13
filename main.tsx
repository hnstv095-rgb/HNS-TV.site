import { createRoot } from "react-dom/client";
import "../hnstv-python/static/css/style.css";
import "../hnstv-python/static/css/auth.css";
import "../hnstv-python/static/css/paid.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(<App />);
