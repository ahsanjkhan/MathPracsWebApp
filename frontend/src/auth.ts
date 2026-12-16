import { postJson } from './api';
import { API_PATH_LOGOUT, LEGACY_AUTH_STORAGE_KEY, LOGGED_IN_STORAGE_KEY } from './constants';

export function isLoggedIn(): boolean {
  localStorage.removeItem(LEGACY_AUTH_STORAGE_KEY);
  return localStorage.getItem(LOGGED_IN_STORAGE_KEY) !== null;
}

export function markLoggedIn(): void {
  localStorage.setItem(LOGGED_IN_STORAGE_KEY, String(Date.now()));
}

export function clearLoggedIn(): void {
  localStorage.removeItem(LOGGED_IN_STORAGE_KEY);
}

export async function logout(): Promise<void> {
  await postJson(API_PATH_LOGOUT, {}).catch(() => undefined);
  clearLoggedIn();
}
