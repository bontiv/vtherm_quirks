import { defineConfig } from "vite";

// `npm run dev` serves the module from http://localhost:5173 while you work on it. The dashboard imports it from another origin, so the
// server must allow it with Access-Control-Allow-Origin.
export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    headers: { "Access-Control-Allow-Origin": "*" },
    // The dashboard is reloaded by hand. The hot update client would try to reach Home Assistant, not this server.
    hmr: false,
  },
  build: {
    // One ES module (and its chunks) in the integration, which serves it. The folder is not committed: the CI and the release build it.
    outDir: "../custom_components/vtherm_quirks/www",
    emptyOutDir: true,
    sourcemap: false,
    lib: {
      entry: { "vtherm-quirks": "src/main.ts" },
      formats: ["es"],
      fileName: (_format, name) => `${name}.js`,
    },
    rollupOptions: { output: { chunkFileNames: "chunks/[name]-[hash].js" } },
  },
});