import { describe, expect, it, vi } from 'vitest';
import { clearLoggedIn, getLoggedInPhoneNumber, isLoggedIn, logout, markLoggedIn } from './auth';
import { LEGACY_AUTH_STORAGE_KEY } from './constants';

describe('auth', () => {
  it('removes tokens stored by the old login and keeps only a logged-in hint', () => {
    localStorage.setItem(LEGACY_AUTH_STORAGE_KEY, JSON.stringify({ idToken: 'old', refreshToken: 'old' }));

    expect(isLoggedIn()).toBe(false);
    expect(localStorage.getItem(LEGACY_AUTH_STORAGE_KEY)).toBeNull();

    markLoggedIn('+15555550123');
    expect(isLoggedIn()).toBe(true);
    expect(getLoggedInPhoneNumber()).toBe('+15555550123');
    clearLoggedIn();
    expect(isLoggedIn()).toBe(false);
  });

  it('logs out through /api without sending any token in the body', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{}', { status: 200 }));
    markLoggedIn('+15555550123');

    await logout();

    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toBe('/api/logout');
    expect((options as RequestInit).body).toBe('{}');
    expect(isLoggedIn()).toBe(false);
  });
});
