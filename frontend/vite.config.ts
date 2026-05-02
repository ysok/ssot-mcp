import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_DEV_PROXY || "http://127.0.0.1:8000";
  return {
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "src"),
      },
    },
    plugins: [react()],
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.ts"],
    },
    server: {
      port: 5173,
      proxy: {
        "/api": { target, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") },
        "/ws": { target, ws: true, changeOrigin: true },
        // Match production nginx: REST lives at /repositories when VITE_API_BASE is empty.
        "/repositories": { target, changeOrigin: true },
      },
    },
  };
});
