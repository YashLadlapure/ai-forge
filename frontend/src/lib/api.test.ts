import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, setAccessToken } from "./api";

const json = (status: number, body?: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status });

const tokenResponse = { access_token: "new-token", token_type: "bearer", expires_in: 900, user: {} };

describe("api client", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("old-token");
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("sends the bearer token and parses JSON", async () => {
    fetchMock.mockResolvedValueOnce(json(200, { ok: true }));
    await expect(api("/me")).resolves.toEqual({ ok: true });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer old-token");
  });

  it("sends FormData as multipart without forcing a JSON content type", async () => {
    fetchMock.mockResolvedValueOnce(json(201, { ok: true }));
    const fd = new FormData();
    fd.append("file", new Blob(["hi"]), "a.txt");
    await api("/projects/p/documents", { method: "POST", body: fd });
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.body).toBe(fd);
    expect((init.headers as Record<string, string>)["Content-Type"]).toBeUndefined();
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, { error: { code: "unauthenticated", message: "expired" } }))
      .mockResolvedValueOnce(json(200, tokenResponse))
      .mockResolvedValueOnce(json(200, { ok: true }));
    await expect(api("/projects")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(String(fetchMock.mock.calls[1][0])).toContain("/auth/refresh");
    const retry = fetchMock.mock.calls[2][1] as RequestInit;
    expect((retry.headers as Record<string, string>).Authorization).toBe("Bearer new-token");
  });

  it("shares one refresh between concurrent 401s", async () => {
    fetchMock.mockImplementation(async (input: string, init?: RequestInit) => {
      if (String(input).includes("/auth/refresh")) return json(200, tokenResponse);
      const auth = (init?.headers as Record<string, string>)?.Authorization;
      return auth === "Bearer new-token" ? json(200, { ok: true }) : json(401, { error: { code: "x", message: "x" } });
    });
    await Promise.all([api("/a"), api("/b"), api("/c")]);
    const refreshes = fetchMock.mock.calls.filter((c) => String(c[0]).includes("/auth/refresh"));
    expect(refreshes).toHaveLength(1);
  });

  it("maps the API error shape to ApiError", async () => {
    fetchMock.mockResolvedValueOnce(json(409, { error: { code: "stale_version", message: "changed" } }));
    const err = await api("/projects/1", { method: "PATCH", body: {} }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: "stale_version", message: "changed" });
  });

  it("returns undefined for 204", async () => {
    fetchMock.mockResolvedValueOnce(json(204));
    await expect(api("/notifications/read-all", { method: "POST" })).resolves.toBeUndefined();
  });
});
