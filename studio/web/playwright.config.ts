import { defineConfig } from "@playwright/test";
import { fileURLToPath } from "node:url";
const repo = fileURLToPath(new URL("../..", import.meta.url));

export default defineConfig({
  testDir: "./e2e",
  timeout: 30000,
  use: {
    baseURL: "http://127.0.0.1:8091",
    channel: "chrome",
    headless: true,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: {
    command: "node studio/web/e2e/serve.mjs",
    cwd: repo,
    url: "http://127.0.0.1:8091/studio-api/session",
    timeout: 30000,
  },
});
