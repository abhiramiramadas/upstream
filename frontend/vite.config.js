import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
  // Recharts alone is ~550 kB minified; that's expected for a dashboard.
  build: { chunkSizeWarningLimit: 700 },
});
