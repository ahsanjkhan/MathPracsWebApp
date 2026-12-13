import { postJson } from './api';
import { API_PATH_LOGIN_REFRESH, API_PATH_LOGOUT, AUTH_STORAGE_KEY, TOKEN_REFRESH_WINDOW_MS } from './constants';

export interface AuthState {
  phoneNumber: string;
  idToken: string;
  accessToken: string;
  refreshToken: string;
  expiresAt: number;
}

export function saveAuth(auth: AuthState): void {
  localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth));
}

export function clearAuth(): void {
  localStorage.removeItem(AUTH_STORAGE_KEY);
}

export function expiresAtFromNow(expiresInSeconds: number): number {
  return Date.now() + expiresInSeconds * 1000;
}

export async function restoreAuth(apiUrl: string): Promise<AuthState | null> {
  const stored = localStorage.getItem(AUTH_STORAGE_KEY);
  if (!stored) {
    return null;
  }
  const auth = JSON.parse(stored) as AuthState;
  if (auth.expiresAt - Date.now() > TOKEN_REFRESH_WINDOW_MS) {
    return auth;
  }
  const { status, data } = await postJson(apiUrl, API_PATH_LOGIN_REFRESH, {
    phoneNumber: auth.phoneNumber,
    refreshToken: auth.refreshToken,
  });
  if (status !== 200) {
    clearAuth();
    return null;
  }
  const refreshed: AuthState = {
    ...auth,
    idToken: data.idToken,
    accessToken: data.accessToken,
    expiresAt: expiresAtFromNow(data.expiresIn),
  };
  saveAuth(refreshed);
  return refreshed;
}

export async function logout(apiUrl: string, auth: AuthState): Promise<void> {
  await postJson(apiUrl, API_PATH_LOGOUT, { refreshToken: auth.refreshToken }).catch(() => undefined);
  clearAuth();
}
