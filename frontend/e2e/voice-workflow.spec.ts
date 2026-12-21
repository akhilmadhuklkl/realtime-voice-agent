import { expect, test } from "@playwright/test";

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
