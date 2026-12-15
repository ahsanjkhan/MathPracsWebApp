import { screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { AuthState } from './auth';
import { AUTH_STORAGE_KEY } from './constants';
import HomePage from './HomePage';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './test/render';

const API_URL = 'https://api.example.com/prod/';

const auth: AuthState = {
  phoneNumber: '+18324174712',
  idToken: 'id-token',
  accessToken: 'access-token',
  refreshToken: 'refresh-token',
  expiresAt: Date.now() + 60 * 60 * 1000,
};

function mockFetch(status: number, body: object) {
  return vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

describe('HomePage', () => {
  it('shows one section per student and sends the ID token', async () => {
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth));
    const fetchMock = mockFetch(200, {
      students: [
        { studentName: 'Isaac SAT', balance: 120, timezone: 'America/Chicago', upcomingSessions: [] },
        { studentName: 'Maya', balance: 0, timezone: 'America/New_York', upcomingSessions: [] },
      ],
    });

    renderWithMantine(<MemoryRouter><HomePage apiUrl={API_URL} auth={auth} onLoggedOut={vi.fn()} /></MemoryRouter>);

    expect(await screen.findByText('Isaac SAT')).toBeInTheDocument();
    expect(screen.getByText('Maya')).toBeInTheDocument();
    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toBe(`${API_URL}students`);
    expect((options as RequestInit).headers).toEqual({ Authorization: 'id-token' });
  });

  it('logs the parent out when the API says the login expired', async () => {
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth));
    mockFetch(401, { message: 'Unauthorized' });
    const onLoggedOut = vi.fn();

    renderWithMantine(<MemoryRouter><HomePage apiUrl={API_URL} auth={auth} onLoggedOut={onLoggedOut} /></MemoryRouter>);

    await waitFor(() => expect(onLoggedOut).toHaveBeenCalled());
    expect(localStorage.getItem(AUTH_STORAGE_KEY)).toBeNull();
  });

  it('shows the error message when the students cannot be loaded', async () => {
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth));
    mockFetch(500, { message: 'Something went wrong. Please try again later.' });

    renderWithMantine(<MemoryRouter><HomePage apiUrl={API_URL} auth={auth} onLoggedOut={vi.fn()} /></MemoryRouter>);

    expect(await screen.findByText('Something went wrong. Please try again later.')).toBeInTheDocument();
  });
});
