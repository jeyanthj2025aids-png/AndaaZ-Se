import { afterEach, describe, expect, it, vi } from "vitest";

describe("API client production domain & CSRF helpers", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
    vi.restoreAllMocks();
  });

  it("resolves relative API and thumbnail URLs against VITE_API_BASE_URL", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://andaaz-se-api.onrender.com/");
    vi.resetModules();
    const { resolveApiUrl } = await import("../api/client");

    expect(resolveApiUrl("/api/videos/vid-1/thumbnail")).toBe(
      "https://andaaz-se-api.onrender.com/api/videos/vid-1/thumbnail"
    );
    expect(resolveApiUrl("api/videos/vid-1/thumbnail")).toBe(
      "https://andaaz-se-api.onrender.com/api/videos/vid-1/thumbnail"
    );
    expect(resolveApiUrl("https://cdn.example.com/thumb.jpg")).toBe(
      "https://cdn.example.com/thumb.jpg"
    );
    expect(resolveApiUrl(null)).toBe("");
  });

  it("preserves same-origin paths when VITE_API_BASE_URL is unset", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    vi.resetModules();
    const { resolveApiUrl } = await import("../api/client");

    expect(resolveApiUrl("/api/videos/vid-1/thumbnail")).toBe(
      "/api/videos/vid-1/thumbnail"
    );
  });

  it("keeps cross-origin CSRF token in memory from login and /me headers", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://andaaz-se-api.onrender.com");
    vi.resetModules();
    const {
      clearCsrfTokenCache,
      fetchCurrentUser,
      hasAuthSessionCookie,
      loginUser,
      logoutUser,
    } = await import("../api/client");

    clearCsrfTokenCache();
    expect(hasAuthSessionCookie()).toBe(false);

    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: new Headers(),
        json: async () => ({
          user: { user_id: "u1", email: "chef@example.com" },
          csrf_token: "csrf-from-login",
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: new Headers({ "X-CSRF-Token": "csrf-from-me" }),
        json: async () => ({ user_id: "u1", email: "chef@example.com" }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: new Headers(),
        json: async () => ({ status: "ok" }),
      });

    await loginUser({ email: "chef@example.com", password: "ChefPassword2026!" });
    expect(hasAuthSessionCookie()).toBe(true);

    await fetchCurrentUser();
    await logoutUser();

    expect(fetchMock.mock.calls[2][0]).toBe(
      "https://andaaz-se-api.onrender.com/api/auth/logout"
    );
    expect(fetchMock.mock.calls[2][1].headers["X-CSRF-Token"]).toBe(
      "csrf-from-me"
    );
    expect(hasAuthSessionCookie()).toBe(false);
  });
});
