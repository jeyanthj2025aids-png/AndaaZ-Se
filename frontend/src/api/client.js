const DEFAULT_PROD_API_BASE_URL = "https://andaaz-se-backend-o52q.onrender.com";
const configuredApiBase = import.meta.env.VITE_API_BASE_URL;
const API_BASE_URL = (
  configuredApiBase !== undefined && configuredApiBase !== ""
    ? configuredApiBase
    : import.meta.env.MODE === "production"
      ? DEFAULT_PROD_API_BASE_URL
      : ""
).replace(/\/+$/, "");
const CSRF_COOKIE_NAME = "andaaz_csrf";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let unauthorizedListeners = new Set();
let inflightRefreshPromise = null;
let inMemoryCsrfToken = "";

export function resolveApiUrl(path) {
  if (!path) {
    return "";
  }
  const value = String(path);
  if (/^https?:\/\//i.test(value)) {
    return value;
  }
  const normalizedPath = value.startsWith("/") ? value : `/${value}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export function clearCsrfTokenCache() {
  inMemoryCsrfToken = "";
}

function captureCsrfFromPayloadOrHeaders(payload, headers) {
  if (payload && typeof payload.csrf_token === "string" && payload.csrf_token) {
    inMemoryCsrfToken = payload.csrf_token;
  }
  const headerToken = headers?.get?.("X-CSRF-Token");
  if (typeof headerToken === "string" && headerToken) {
    inMemoryCsrfToken = headerToken;
  }
}

export function registerUnauthorizedListener(listener) {
  unauthorizedListeners.add(listener);
  return () => {
    unauthorizedListeners.delete(listener);
  };
}

function notifyUnauthorized() {
  inMemoryCsrfToken = "";
  for (const listener of unauthorizedListeners) {
    try {
      listener();
    } catch {
      // Ignore listener cleanup errors
    }
  }
}

export function getCookieValue(name) {
  if (typeof document === "undefined" || !document.cookie) {
    return "";
  }
  const prefix = `${name}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return "";
}

function getActiveCsrfToken() {
  return inMemoryCsrfToken || getCookieValue(CSRF_COOKIE_NAME);
}

export function hasAuthSessionCookie() {
  return Boolean(getActiveCsrfToken());
}

export class ApiClientError extends Error {
  constructor(message, { status = null, code = "network_error" } = {}) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

async function tryRefreshSession() {
  if (inflightRefreshPromise) {
    return inflightRefreshPromise;
  }
  inflightRefreshPromise = (async () => {
    try {
      const headers = { Accept: "application/json" };
      const csrf = getActiveCsrfToken();
      if (csrf) {
        headers["X-CSRF-Token"] = csrf;
      }
      const resp = await fetch(`${API_BASE_URL}/api/auth/refresh`, {
        method: "POST",
        headers,
        credentials: "include",
      });
      let refreshPayload = null;
      if (resp.ok) {
        try {
          refreshPayload = await resp.clone().json();
        } catch {
          refreshPayload = null;
        }
        captureCsrfFromPayloadOrHeaders(refreshPayload, resp.headers);
      }
      return resp.ok;
    } catch {
      return false;
    } finally {
      inflightRefreshPromise = null;
    }
  })();
  return inflightRefreshPromise;
}

async function requestJson(
  path,
  { method = "GET", body = undefined, signal, _retriedAuth = false } = {}
) {
  const url = `${API_BASE_URL}${path}`;
  let response;

  const headers = { Accept: "application/json" };
  let encodedBody;
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    encodedBody = JSON.stringify(body);
  }
  if (MUTATING_METHODS.has(method.toUpperCase())) {
    const csrf = getActiveCsrfToken();
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  try {
    response = await fetch(url, {
      method,
      headers,
      body: encodedBody,
      credentials: "include",
      signal,
    });
  } catch (err) {
    if (err.name === "AbortError") {
      throw err;
    }
    throw new ApiClientError(
      "Unable to reach the backend API. Ensure the FastAPI server is running.",
      { code: "network_error" }
    );
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (response.ok) {
    if (path === "/api/auth/logout" || path === "/api/auth/reset-password") {
      inMemoryCsrfToken = "";
    } else {
      captureCsrfFromPayloadOrHeaders(payload, response.headers);
    }
  }

  const canAttemptRefresh =
    response.status === 401 &&
    !_retriedAuth &&
    path !== "/api/auth/login" &&
    path !== "/api/auth/register" &&
    path !== "/api/auth/refresh" &&
    path !== "/api/health" &&
    hasAuthSessionCookie();

  if (canAttemptRefresh) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return requestJson(path, {
        method,
        body,
        signal,
        _retriedAuth: true,
      });
    }
    notifyUnauthorized();
  } else if (
    response.status === 401 &&
    path !== "/api/auth/login" &&
    path !== "/api/auth/me" &&
    path !== "/api/auth/refresh"
  ) {
    notifyUnauthorized();
  }

  if (!response.ok) {
    const message =
      payload?.error?.message ||
      `Backend returned HTTP ${response.status} while calling ${path}.`;
    const code = payload?.error?.code || "http_error";
    throw new ApiClientError(message, { status: response.status, code });
  }

  return payload;
}

export async function fetchHealth({ signal } = {}) {
  return requestJson("/api/health", { method: "GET", signal });
}

export async function fetchCurrentUser({ signal } = {}) {
  return requestJson("/api/auth/me", { method: "GET", signal });
}

export async function registerUser(
  { fullName, email, password, confirmPassword },
  { signal } = {}
) {
  return requestJson("/api/auth/register", {
    method: "POST",
    body: {
      full_name: fullName,
      email,
      password,
      confirm_password: confirmPassword,
    },
    signal,
  });
}

export async function loginUser(
  { email, password, rememberMe = false },
  { signal } = {}
) {
  return requestJson("/api/auth/login", {
    method: "POST",
    body: {
      email,
      password,
      remember_me: Boolean(rememberMe),
    },
    signal,
  });
}

export async function logoutUser({ signal } = {}) {
  return requestJson("/api/auth/logout", {
    method: "POST",
    signal,
  });
}

export async function verifyEmailToken(token, { signal } = {}) {
  return requestJson("/api/auth/verify-email", {
    method: "POST",
    body: { token },
    signal,
  });
}

export async function resendVerificationEmail(email, { signal } = {}) {
  return requestJson("/api/auth/resend-verification", {
    method: "POST",
    body: { email },
    signal,
  });
}

export async function requestPasswordReset(email, { signal } = {}) {
  return requestJson("/api/auth/forgot-password", {
    method: "POST",
    body: { email },
    signal,
  });
}

export async function confirmPasswordReset(
  { token, newPassword, confirmPassword },
  { signal } = {}
) {
  return requestJson("/api/auth/reset-password", {
    method: "POST",
    body: {
      token,
      new_password: newPassword,
      confirm_password: confirmPassword,
    },
    signal,
  });
}

export async function fetchVideoMetadata(videoId, { signal } = {}) {
  return requestJson(`/api/videos/${encodeURIComponent(videoId)}`, {
    method: "GET",
    signal,
  });
}

export async function fetchDashboard({
  limit = 12,
  offset = 0,
  search = "",
  status = "",
  signal,
} = {}) {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  if (search && search.trim()) {
    params.set("search", search.trim());
  }
  if (status && status !== "all") {
    params.set("status", status);
  }
  return requestJson(`/api/dashboard?${params.toString()}`, {
    method: "GET",
    signal,
  });
}

export async function fetchPreferences({ signal } = {}) {
  return requestJson("/api/preferences", { method: "GET", signal });
}

export async function savePreferences(preferences, { signal } = {}) {
  return requestJson("/api/preferences", {
    method: "PUT",
    body: preferences,
    signal,
  });
}

export async function clearPreferences({ signal } = {}) {
  return requestJson("/api/preferences", { method: "DELETE", signal });
}

export async function fetchDashboardRecommendations({
  refresh = false,
  signal,
} = {}) {
  const query = refresh ? "?refresh=true" : "";
  return requestJson(`/api/recommendations${query}`, {
    method: "GET",
    signal,
  });
}

export async function fetchVideoRecommendations(
  videoId,
  { refresh = false, signal } = {}
) {
  const query = refresh ? "?refresh=true" : "";
  return requestJson(
    `/api/videos/${encodeURIComponent(videoId)}/recommendations${query}`,
    {
      method: "GET",
      signal,
    }
  );
}

export async function startMediaProcessing(videoId, { signal } = {}) {
  return requestJson(`/api/videos/${encodeURIComponent(videoId)}/process`, {
    method: "POST",
    signal,
  });
}

export async function fetchMediaProcessingStatus(videoId, { signal } = {}) {
  return requestJson(`/api/videos/${encodeURIComponent(videoId)}/processing`, {
    method: "GET",
    signal,
  });
}

export async function startTranscription(
  videoId,
  { languageMode = "en-IN", signal } = {}
) {
  return requestJson(`/api/videos/${encodeURIComponent(videoId)}/transcribe`, {
    method: "POST",
    body: { language_mode: languageMode },
    signal,
  });
}

export async function fetchTranscriptionStatus(videoId, { signal } = {}) {
  return requestJson(`/api/videos/${encodeURIComponent(videoId)}/transcription`, {
    method: "GET",
    signal,
  });
}

export async function startVisualAnalysis(videoId, { signal } = {}) {
  return requestJson(
    `/api/videos/${encodeURIComponent(videoId)}/analyze-visuals`,
    {
      method: "POST",
      signal,
    }
  );
}

export async function fetchVisualAnalysisStatus(videoId, { signal } = {}) {
  return requestJson(
    `/api/videos/${encodeURIComponent(videoId)}/visual-analysis`,
    {
      method: "GET",
      signal,
    }
  );
}

export async function startRecipeSynthesis(videoId, { signal } = {}) {
  return requestJson(
    `/api/videos/${encodeURIComponent(videoId)}/synthesize-recipe`,
    {
      method: "POST",
      signal,
    }
  );
}

export async function fetchRecipeStatus(videoId, { signal } = {}) {
  return requestJson(
    `/api/videos/${encodeURIComponent(videoId)}/recipe`,
    {
      method: "GET",
      signal,
    }
  );
}

export async function translateRecipe(
  videoId,
  targetLanguage,
  { signal } = {}
) {
  return requestJson(
    `/api/videos/${encodeURIComponent(videoId)}/translate-recipe`,
    {
      method: "POST",
      body: { target_language: targetLanguage },
      signal,
    }
  );
}

export function uploadVideo(file, { onProgress, signal } = {}) {
  const url = `${API_BASE_URL}/api/videos/upload`;

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let settled = false;

    const cleanupSignal = () => {
      if (signal && abortHandler) {
        signal.removeEventListener("abort", abortHandler);
      }
    };

    const abortHandler = () => {
      if (!settled) {
        xhr.abort();
      }
    };

    if (signal) {
      if (signal.aborted) {
        reject(new ApiClientError("Upload cancelled.", { code: "upload_cancelled" }));
        return;
      }
      signal.addEventListener("abort", abortHandler);
    }

    xhr.open("POST", url);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");
    const csrfToken = getActiveCsrfToken();
    if (csrfToken) {
      xhr.setRequestHeader("X-CSRF-Token", csrfToken);
    }

    xhr.upload.onprogress = (event) => {
      if (!onProgress) {
        return;
      }
      const total = event.lengthComputable && event.total > 0 ? event.total : file.size;
      const loaded = Math.min(event.loaded, total);
      const percent = total > 0 ? Math.round((loaded / total) * 100) : 0;
      onProgress({ loaded, total, percent });
    };

    xhr.onload = () => {
      settled = true;
      cleanupSignal();

      let payload = null;
      try {
        payload = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        payload = null;
      }

      if (xhr.status >= 200 && xhr.status < 300 && payload) {
        resolve(payload);
        return;
      }

      const message =
        payload?.error?.message ||
        `Upload failed with HTTP ${xhr.status}.`;
      const code = payload?.error?.code || "http_error";
      reject(new ApiClientError(message, { status: xhr.status, code }));
    };

    xhr.onerror = () => {
      settled = true;
      cleanupSignal();
      reject(
        new ApiClientError(
          "Network error while uploading video. Ensure the backend server is reachable.",
          { code: "network_error" }
        )
      );
    };

    xhr.onabort = () => {
      settled = true;
      cleanupSignal();
      reject(
        new ApiClientError("Upload cancelled.", { code: "upload_cancelled" })
      );
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}
