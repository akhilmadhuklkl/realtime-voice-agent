import { expect, test } from "@playwright/test";

declare global {
  interface Window {
    __speechCalls?: string[];
  }
}

test("mock appointment flow keeps a proposal pending until confirmation", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Start a mock session" }).click();

  await expect(page.getByRole("textbox", { name: "Message the scheduling assistant" })).toBeVisible();
  await page.getByRole("textbox", { name: "Message the scheduling assistant" }).fill("Check appointment availability");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText(/I found \d+ mock appointment slots/)).toBeVisible();
  await expect(page.getByText(/list_availability/)).toBeVisible();

  await page.getByRole("button", { name: /^Ask to book / }).first().click();
  await expect(page.getByText("Nothing is booked yet. Confirm this exact time to continue.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Confirm appointment" })).toBeVisible();

  await page.getByRole("button", { name: "Confirm appointment" }).click();
  await expect(page.getByText(/Appointment confirmed\. Booking reference/)).toBeVisible();
  await expect(page.getByText("Confirmed ·", { exact: false })).toBeVisible();
  await expect(page.getByText(/confirm_booking · Booking confirmed/)).toBeVisible();

  await page.getByRole("button", { name: "End session" }).click();
  await expect(page.getByText("Ended", { exact: true })).toBeVisible();
});

test("browser speech permission denial leaves the text fallback usable", async ({ page }) => {
  await page.addInitScript(() => {
    class DeniedSpeechRecognition {
      lang = "";
      continuous = false;
      interimResults = false;
      onresult: ((event: { resultIndex: number; results: unknown[] }) => void) | null = null;
      onerror: ((event: { error: string }) => void) | null = null;
      onend: (() => void) | null = null;

      start() {
        window.setTimeout(() => {
          this.onerror?.({ error: "not-allowed" });
          this.onend?.();
        }, 0);
      }

      stop() {
        this.onend?.();
      }
    }

    Object.defineProperty(window, "SpeechRecognition", { value: DeniedSpeechRecognition });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Start a mock session" }).click();
  await page.getByRole("button", { name: "Start voice input" }).click();

  await expect(page.locator(".error-alert")).toContainText(
    "Microphone permission was denied. Allow microphone access or use the text box.",
  );
  await expect(page.getByRole("textbox", { name: "Message the scheduling assistant" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Start voice input" })).toBeEnabled();
});

test("new mock speech replies cancel previous playback", async ({ page }) => {
  await page.addInitScript(() => {
    const calls: string[] = [];
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: {
        cancel: () => calls.push("cancel"),
        speak: () => calls.push("speak"),
      },
    });
    Object.defineProperty(window, "__speechCalls", { value: calls });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Start a mock session" }).click();
  const input = page.getByRole("textbox", { name: "Message the scheduling assistant" });
  await input.fill("Hello there");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("I can check appointment availability or prepare a booking proposal.")).toBeVisible();

  await input.fill("Can you help again?");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByText("I can check appointment availability or prepare a booking proposal.")).toHaveCount(2);

  const calls = await page.evaluate(() => window.__speechCalls ?? []);
  expect(calls).toEqual(["cancel", "speak", "cancel", "speak"]);
});

test("keyboard users can skip to the conversation and hear the selected mode", async ({ page }) => {
  await page.goto("/");
  const skipLink = page.getByRole("link", { name: "Skip to voice conversation" });

  await page.keyboard.press("Tab");
  await expect(skipLink).toBeFocused();
  await expect(skipLink).toBeInViewport();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Voice conversation" })).toBeFocused();

  const mockMode = page.getByRole("button", { name: "Mock", exact: true });
  const realtimeMode = page.getByRole("button", { name: "Realtime", exact: true });
  await expect(mockMode).toHaveAttribute("aria-pressed", "true");
  await expect(realtimeMode).toHaveAttribute("aria-pressed", "false");
  await realtimeMode.click();
  await expect(mockMode).toHaveAttribute("aria-pressed", "false");
  await expect(realtimeMode).toHaveAttribute("aria-pressed", "true");
});
