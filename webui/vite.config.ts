import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  server: {
    allowedHosts: ["tqd.tail496c36.ts.net"],
  },
  preview: {
    allowedHosts: ["tqd.tail496c36.ts.net"],
  },
});
