import { defineConfig } from "vitest/config";

// Tests cover plain logic only, so no browser or React plugin is needed.
export default defineConfig({ test: { environment: "node", include: ["src/**/*.test.ts"] } });
