import react from "@vitejs/plugin-react";
import { defaultClientConditions } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // index.html names the commit Vercel built, which the live workflow looks for
  envPrefix: ["VITE_", "VERCEL_GIT_COMMIT_SHA"],
  // without it the build gets a second copy of the 15 MB runtime, which src/voice/files.ts fetches
  resolve: { conditions: [...defaultClientConditions, "onnxruntime-web-use-extern-wasm"] },
  worker: { format: "es" },
  // found only at the first tap on the microphone, where the dev server would reload the page
  optimizeDeps: { include: ["onnxruntime-web/wasm"] },
  // the security headers stop fonts and scripts that are written into the page as data: addresses
  build: { assetsInlineLimit: 0 },
  // globals lets Testing Library clean the page up after each test by itself
  test: { environment: "jsdom", globals: true },
});
