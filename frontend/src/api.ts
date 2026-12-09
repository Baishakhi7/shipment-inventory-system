/*
 * One place for every backend address + the login token.
 *
 * Instead of writing "http://localhost:8000" in every page, pages use
 * shipmentApi / inventoryApi / authApi. Each one:
 *   1. knows its base URL (can be changed at build time with VITE_* vars)
 *   2. automatically adds "Authorization: Bearer <token>" to every request
 *   3. logs the user out if a request comes back 401 (token expired)
 */
import axios from "axios";
import type { AxiosInstance } from "axios";

export const TOKEN_KEY = "shiptrack_token";
export const USER_KEY = "shiptrack_user";

const env = import.meta.env;

export const SHIPMENT_API_URL = env.VITE_SHIPMENT_API_URL || "http://localhost:8000";
export const INVENTORY_API_URL = env.VITE_INVENTORY_API_URL || "http://localhost:8001";
export const AUTH_API_URL = env.VITE_AUTH_API_URL || "http://localhost:8002";

// Browser storage can be blocked (private mode etc.), so never let it crash the app
export function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function writeStorage(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* ignore */
  }
}

// Called by the 401 handler; AuthProvider sets this so it can update the UI
let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

function createApi(baseURL: string): AxiosInstance {
  const api = axios.create({ baseURL });

  // BEFORE each request: attach the token
  api.interceptors.request.use((config) => {
    const token = readStorage(TOKEN_KEY);
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  });

  // AFTER each response: if the token was rejected, log out
  api.interceptors.response.use(
    (response) => response,
    (error) => {
      if (error.response?.status === 401 && readStorage(TOKEN_KEY)) {
        onUnauthorized();
      }
      return Promise.reject(error);
    }
  );

  return api;
}

export const shipmentApi = createApi(SHIPMENT_API_URL);
export const inventoryApi = createApi(INVENTORY_API_URL);
export const authApi = createApi(AUTH_API_URL);

// Turns any error into a message we can show on screen
export function errorMessage(error: any, fallback: string): string {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg;  // 422 validation
  return fallback;
}
