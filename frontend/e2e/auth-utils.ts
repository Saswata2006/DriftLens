import type { APIRequestContext } from "@playwright/test";

export async function csrfHeaders(request: APIRequestContext, apiBase: string) {
  const response = await request.get(`${apiBase}/auth/session`);
  if (!response.ok()) throw new Error(`Browser session unavailable: HTTP ${response.status()}`);
  const session = (await response.json()) as { csrf_token: string };
  return { "X-CSRF-Token": session.csrf_token };
}
