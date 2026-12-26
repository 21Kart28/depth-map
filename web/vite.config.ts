import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // index.html names the commit Vercel built, which the live workflow looks for
  envPrefix: ["VITE_", "VERCEL_GIT_COMMIT_SHA"],
  // globals lets Testing Library clean the page up after each test by itself
  test: { environment: "jsdom", globals: true },
});
