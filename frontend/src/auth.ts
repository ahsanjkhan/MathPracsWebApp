import { postJson } from './api';
import { API_PATH_LOGOUT, LEGACY_AUTH_STORAGE_KEY, LOGGED_IN_STORAGE_KEY, LOGGED_IN_STORAGE_VALUE } from './constants';

export function isLoggedIn(): boolean {
  localStorage.removeItem(LEGACY_AUTH_STORAGE_KEY);
  if (localStorage.getItem(LOGGED_IN_STORAGE_KEY) === null) {
    return false;
  }
  markLoggedIn();
  return true;
}

export function markLoggedIn(): void {
  localStorage.setItem(LOGGED_IN_STORAGE_KEY, LOGGED_IN_STORAGE_VALUE);
}

export function clearLoggedIn(): void {
  localStorage.removeItem(LOGGED_IN_STORAGE_KEY);
}

export async function logout(): Promise<void> {
  await postJson(API_PATH_LOGOUT, {}).catch(() => undefined);
  clearLoggedIn();
}
