import { Capacitor } from '@capacitor/core';

const DEFAULT_API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1';

const API_URL_STORAGE_KEY = 'shiftflow_api_url';
const MOBILE_TOKEN_STORAGE_KEY = 'shiftflow_mobile_token';

let memoryCsrfToken: string | null = null;
let memorySessionToken: string | null = null;

export function isNativeMobile(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

export function normalizeApiBaseUrl(rawUrl: string): string {
  const cleaned = rawUrl.trim().replace(/\/+$/, '');
  if (!cleaned) return '';
  return cleaned.endsWith('/api/v1') ? cleaned : `${cleaned}/api/v1`;
}

export function getDefaultApiBaseUrl(): string {
  return normalizeApiBaseUrl(DEFAULT_API_BASE_URL);
}

export function getApiBaseUrl(): string {
  try {
    const custom = localStorage.getItem(API_URL_STORAGE_KEY);
    if (custom && custom.trim()) {
      return normalizeApiBaseUrl(custom);
    }
  } catch {
    // ignorar si localStorage no está disponible
  }
  return normalizeApiBaseUrl(DEFAULT_API_BASE_URL);
}

export function setApiBaseUrl(url: string): void {
  try {
    const normalized = normalizeApiBaseUrl(url);
    if (normalized) {
      localStorage.setItem(API_URL_STORAGE_KEY, normalized);
    } else {
      localStorage.removeItem(API_URL_STORAGE_KEY);
    }
  } catch {
    // ignorar
  }
}

export async function checkServerHealth(rawUrl: string): Promise<boolean> {
  const base = normalizeApiBaseUrl(rawUrl);
  if (!base) return false;
  const response = await fetch(`${base}/health/live`);
  return response.ok;
}

export function setCsrfToken(token: string | null): void {
  memoryCsrfToken = token;
}

export function getMobileSessionToken(): string | null {
  if (memorySessionToken) return memorySessionToken;
  try {
    return localStorage.getItem(MOBILE_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setMobileSessionToken(token: string | null): void {
  memorySessionToken = token;
  try {
    if (token) {
      localStorage.setItem(MOBILE_TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(MOBILE_TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignorar
  }
}

function readCsrfCookie(): string | null {
  if (typeof document === 'undefined') return null;
  const match = document.cookie
    .split('; ')
    .find((row) => row.startsWith('shiftflow_csrf='));
  return match ? decodeURIComponent(match.split('=')[1]) : null;
}

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (options.method ?? 'GET').toUpperCase();
  const headers = new Headers(options.headers);
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const mobileToken = getMobileSessionToken();
  if (mobileToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${mobileToken}`);
  }

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = memoryCsrfToken ?? readCsrfCookie();
    if (csrf) {
      headers.set('X-CSRF-Token', csrf);
    }
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (!response.ok) {
    let detail = `Error HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as {
        detail?: string | { message?: string };
      };
      if (typeof payload.detail === 'string') {
        detail = payload.detail;
      } else if (
        payload.detail &&
        typeof payload.detail === 'object' &&
        typeof payload.detail.message === 'string'
      ) {
        detail = payload.detail.message;
      }
    } catch {
      // mantener mensaje genérico si no hay JSON
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function downloadExcel(path: string, filename: string): Promise<void> {
  const headers = new Headers();
  const mobileToken = getMobileSessionToken();
  if (mobileToken) {
    headers.set('Authorization', `Bearer ${mobileToken}`);
  }
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    headers,
    credentials: 'include',
  });
  if (!response.ok) {
    throw new ApiError(response.status, 'No se pudo exportar el archivo Excel.');
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function formatMinutesAsTime(minute: number): string {
  const normalized = minute % 1440;
  const h = Math.floor(normalized / 60);
  const m = normalized % 60;
  const suffix = minute >= 1440 ? ' (+1d)' : '';
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}${suffix}`;
}

export function formatDuration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m === 0 ? `${h} h` : `${h} h ${m} m`;
}

export function saveReadCache<T>(key: string, data: T): void {
  try {
    localStorage.setItem(`shiftflow_cache_${key}`, JSON.stringify(data));
  } catch {
    // ignorar si localStorage está lleno o restringido
  }
}

export function loadReadCache<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(`shiftflow_cache_${key}`);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}
