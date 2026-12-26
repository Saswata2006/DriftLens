import { request } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { dirname } from "node:path";

export default async function globalSetup() {
  const username = process.env.DRIFTLENS_OWNER_USERNAME;
  const password = process.env.PLAYWRIGHT_OWNER_PASSWORD;
  if (!username || !password) throw new Error("Isolated browser credentials are required");
  const context = await request.newContext({ baseURL: "http://127.0.0.1:8000" });
  try {
    const response = await context.post("/auth/login", { data: { username, password } });
    if (!response.ok()) throw new Error(`Browser login setup failed: HTTP ${response.status()}`);
    const statePath = process.env.PLAYWRIGHT_STORAGE_STATE ?? "test-results/owner-session.json";
    await mkdir(dirname(statePath), { recursive: true });
    await context.storageState({ path: statePath });
  } finally {
    await context.dispose();
  }
}
