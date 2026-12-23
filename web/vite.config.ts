import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // globals lets Testing Library clean the page up after each test by itself
  test: { environment: "jsdom", globals: true },
});
