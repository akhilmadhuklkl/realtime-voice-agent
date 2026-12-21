import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const e2eDatabasePath = join(tmpdir(), `voice-agent-e2e-${process.pid}.sqlite`).replaceAll("\\", "/");
const e2eDatabaseUrl = `sqlite:///${e2eDatabasePath}`;
const e2eApiPort = process.env.E2E_API_PORT ?? "18766";
const e2eWebPort = process.env.E2E_WEB_PORT ?? "3000";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: `http://127.0.0.1:${e2eWebPort}`,
    channel:
      process.env.CI ||
      process.platform !== "win32" ||
      process.env.PLAYWRIGHT_USE_BUNDLED_CHROMIUM
        ? undefined
        : "chrome",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
  webServer: [
    {
      command:
        `uv --directory ../backend run --locked --no-sync python -m alembic upgrade head && uv --directory ../backend run --locked --no-sync python -m uvicorn app.main:app --host 127.0.0.1 --port ${e2eApiPort}`,
      url: `http://127.0.0.1:${e2eApiPort}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { DATABASE_URL: e2eDatabaseUrl },
    },
    {
      command: `pnpm dev --hostname 127.0.0.1 --port ${e2eWebPort}`,
      url: `http://127.0.0.1:${e2eWebPort}`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { NEXT_PUBLIC_API_URL: `http://127.0.0.1:${e2eApiPort}` },
    },
  ],
});
