import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API listens on 8000 inside Compose and on 8242 natively. changeOrigin keeps the Host header aligned
// with the API's expectations when the dev server proxies requests.
const target = process.env.P42_API_URL || "http://127.0.0.1:8242";
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics"].map((path) => [path, { target, changeOrigin: true }]),
);

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
});
