import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const e2eDatabasePath = join(tmpdir(), `voice-agent-e2e-${process.pid}.sqlite`).replaceAll("\\", "/");
const e2eDatabaseUrl = `sqlite:///${e2eDatabasePath}`;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://127.0.0.1:3000",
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
        "uv --directory ../backend run --locked --no-sync python -m alembic upgrade head && uv --directory ../backend run --locked --no-sync python -m uvicorn app.main:app --host 127.0.0.1 --port 18766",
      url: "http://127.0.0.1:18766/health",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { DATABASE_URL: e2eDatabaseUrl },
    },
    {
      command: "pnpm dev --hostname 127.0.0.1 --port 3000",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { NEXT_PUBLIC_API_URL: "http://127.0.0.1:18766" },
    },
  ],
});
