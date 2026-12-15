import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { lingui } from "@lingui/vite-plugin";
import { fileURLToPath } from "node:url";

const host = process.env.TAURI_DEV_HOST;

// https://vite.dev/config/
export default defineConfig(async ({ mode }) => {
  // `--mode release` (the .deb): the developer's own keys stay out of the shipped app. An empty environment value beats .env.
  if (mode === "release") {
    for (const name of Object.keys(loadEnv(mode, process.cwd(), "VITE_"))) {
      if (/KEY|TOKEN|SECRET|PASSWORD/.test(name)) process.env[name] = "";
    }
  }
  return {
  plugins: [
    react({
      babel: {
        plugins: ["@lingui/babel-plugin-lingui-macro"],
      },
    }),
    tailwindcss(),
    lingui(),
  ],

  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    host: "127.0.0.1",
    hmr: host
      ? {
        protocol: "ws",
        host,
        port: 1421,
      }
      : undefined,
    watch: {
      ignored: ["**/src-tauri/**"],
    },
  },
  // Two pages: the app, and the startup window shown while it loads (see src-tauri/tauri.conf.json).
  build: {
    rollupOptions: {
      input: {
        main: fileURLToPath(new URL("./index.html", import.meta.url)),
        splash: fileURLToPath(new URL("./splash.html", import.meta.url)),
      },
    },
  },
  envPrefix: ["VITE_", "TAURI_"],
  };
});
