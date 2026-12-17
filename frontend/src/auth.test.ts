import { describe, expect, it, vi } from 'vitest';
import { clearLoggedIn, isLoggedIn, logout, markLoggedIn } from './auth';
import { LEGACY_AUTH_STORAGE_KEY, LOGGED_IN_STORAGE_KEY } from './constants';

describe('auth', () => {
  it('removes tokens stored by the old login and keeps only a logged-in flag', () => {
    localStorage.setItem(LEGACY_AUTH_STORAGE_KEY, JSON.stringify({ idToken: 'old', refreshToken: 'old' }));

    expect(isLoggedIn()).toBe(false);
    expect(localStorage.getItem(LEGACY_AUTH_STORAGE_KEY)).toBeNull();

    markLoggedIn();
    expect(isLoggedIn()).toBe(true);
    expect(localStorage.getItem(LOGGED_IN_STORAGE_KEY)).toBe('true');
    clearLoggedIn();
    expect(isLoggedIn()).toBe(false);
  });

  it('replaces a phone number stored by the previous version with the flag', () => {
    localStorage.setItem(LOGGED_IN_STORAGE_KEY, '+12025550123');

    expect(isLoggedIn()).toBe(true);
    expect(localStorage.getItem(LOGGED_IN_STORAGE_KEY)).toBe('true');
  });

  it('logs out through /api without sending any token in the body', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }));
    markLoggedIn();

    await logout();

    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toBe('/api/logout');
    expect((options as RequestInit).body).toBe('{}');
    expect(isLoggedIn()).toBe(false);
  });
});
