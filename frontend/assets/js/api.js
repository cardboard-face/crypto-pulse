/**
 * Reusable API client for CryptoPulse backend communication.
 */

const TOKEN_KEY = "cp_access_token";
const USER_KEY = "cp_user_profile";

function resolveApiBase() {
  if (window.CP_API_BASE) return window.CP_API_BASE;
  const { protocol, hostname, port } = window.location;
  if (port === "8000" && (protocol === "http:" || protocol === "https:")) {
    return `${window.location.origin}/api/v1`;
  }
  return "http://127.0.0.1:8000/api/v1";
}

export class ApiError extends Error {
  constructor(message, status, detail = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

class ApiClient {
  constructor() {
    this.baseUrl = resolveApiBase();
    this._activeRequests = 0;
    this._loadingListeners = new Set();
  }

  onLoadingChange(listener) {
    this._loadingListeners.add(listener);
    return () => this._loadingListeners.delete(listener);
  }

  _notifyLoading() {
    const isLoading = this._activeRequests > 0;
    this._loadingListeners.forEach((fn) => fn(isLoading));
  }

  getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }

  getUser() {
    const raw = localStorage.getItem(USER_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }

  setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
    window.dispatchEvent(new CustomEvent("cp:auth-changed", { detail: { user } }));
  }

  clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    window.dispatchEvent(new CustomEvent("cp:auth-changed", { detail: { user: null } }));
  }

  isAuthenticated() {
    return Boolean(this.getToken());
  }

  async request(path, options = {}) {
    const url = `${this.baseUrl}${path}`;
    const headers = {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    };

    const token = this.getToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }

    this._activeRequests += 1;
    this._notifyLoading();

    try {
      const response = await fetch(url, {
        ...options,
        headers,
        body: options.body && typeof options.body !== "string" ? JSON.stringify(options.body) : options.body,
      });

      if (response.status === 204) {
        return null;
      }

      let data = null;
      const contentType = response.headers.get("content-type") || "";
      if (contentType.includes("application/json")) {
        data = await response.json();
      } else {
        const text = await response.text();
        data = text ? { message: text } : null;
      }

      if (!response.ok) {
        if (response.status === 401 && token) {
          this.clearSession();
        }
        const msg =
          (data && (data.detail || data.message)) ||
          `Request failed with HTTP ${response.status}`;
        throw new ApiError(msg, response.status, data);
      }

      return data;
    } catch (err) {
      if (err instanceof ApiError) throw err;
      throw new ApiError(
        err.message || "Network error: unable to reach backend API",
        0,
        null
      );
    } finally {
      this._activeRequests = Math.max(0, this._activeRequests - 1);
      this._notifyLoading();
    }
  }

  get(path) {
    return this.request(path, { method: "GET" });
  }

  post(path, body) {
    return this.request(path, { method: "POST", body });
  }

  put(path, body) {
    return this.request(path, { method: "PUT", body });
  }

  delete(path) {
    return this.request(path, { method: "DELETE" });
  }
}

export const api = new ApiClient();
