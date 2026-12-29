import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["test/**/*.test.ts"],
    environment: "node",
    // Keep the sandbox's no-network promise: tests must not perform live calls.
    // The mock provider and injected fetchImpl make every test hermetic.
    pool: "forks",
  },
});
