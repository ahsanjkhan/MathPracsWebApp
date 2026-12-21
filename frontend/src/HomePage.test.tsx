import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import HomePage from './HomePage';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './test/render';

function jsonResponse(status: number, body: object) {
  return new Response(JSON.stringify(body), { status });
}

describe('HomePage', () => {
  it('shows one section per student from /api and passes up the logged-in number, sending no token itself', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(200, {
      phoneNumber: '+15555550100',
      students: [
        { studentName: 'Isaac SAT', balance: 120, timezone: 'America/Chicago', docUrl: null, paymentDocUrl: null, upcomingSessions: [] },
        { studentName: 'Maya', balance: 0, timezone: 'America/New_York', docUrl: null, paymentDocUrl: null, upcomingSessions: [] },
      ],
    }));

    const onPhoneNumberLoaded = vi.fn();
    renderWithMantine(<MemoryRouter><HomePage onLoggedOut={vi.fn()} onPhoneNumberLoaded={onPhoneNumberLoaded} /></MemoryRouter>);

    expect(await screen.findByText('Isaac SAT')).toBeInTheDocument();
    expect(screen.getByText('Maya')).toBeInTheDocument();
    expect(onPhoneNumberLoaded).toHaveBeenCalledWith('+15555550100');
    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toBe('/api/students');
    expect(options).toBeUndefined();
  });

  it('refreshes the login once and retries when the ID token has expired', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse(401, { message: 'Unauthorized' }))
      .mockResolvedValueOnce(jsonResponse(200, {}))
      .mockResolvedValueOnce(jsonResponse(200, { phoneNumber: '+15555550100', students: [] }));
    const onLoggedOut = vi.fn();

    const onPhoneNumberLoaded = vi.fn();
    renderWithMantine(<MemoryRouter><HomePage onLoggedOut={onLoggedOut} onPhoneNumberLoaded={onPhoneNumberLoaded} /></MemoryRouter>);

    await waitFor(() => expect(onPhoneNumberLoaded).toHaveBeenCalledWith('+15555550100'));
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual(['/api/students', '/api/login/refresh', '/api/students']);
    expect(fetchMock.mock.calls[1][1]).toEqual({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    expect(onLoggedOut).not.toHaveBeenCalled();
  });

  it('logs the parent out when the login cannot be refreshed', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse(401, { message: 'Unauthorized' }))
      .mockResolvedValueOnce(jsonResponse(401, { message: 'Your session has expired. Please log in again.' }));
    const onLoggedOut = vi.fn();

    renderWithMantine(<MemoryRouter><HomePage onLoggedOut={onLoggedOut} onPhoneNumberLoaded={vi.fn()} /></MemoryRouter>);

    await waitFor(() => expect(onLoggedOut).toHaveBeenCalled());
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('shows the error message when the students cannot be loaded', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(500, { message: 'Something went wrong. Please try again later.' }));

    renderWithMantine(<MemoryRouter><HomePage onLoggedOut={vi.fn()} onPhoneNumberLoaded={vi.fn()} /></MemoryRouter>);

    expect(await screen.findByText('Something went wrong. Please try again later.')).toBeInTheDocument();
  });

  it('loads the next session after the shown one is cancelled', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-12-20T12:00:00Z'));
    const student = { studentName: 'Isaac SAT', balance: 0, timezone: 'America/Chicago', docUrl: null, paymentDocUrl: null, lateCancellationsRemaining: 3 };
    const firstSession = { sessionId: 'first', utcStart: '2026-12-21T00:00:00Z', utcEnd: '2026-12-21T01:00:00Z', isDemo: false, tutorName: 'Shabbar' };
    const nextSession = { sessionId: 'next', utcStart: '2026-12-22T00:00:00Z', utcEnd: '2026-12-22T01:00:00Z', isDemo: false, tutorName: 'Ibrahim' };
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse(200, { phoneNumber: '+15555550100', students: [{ ...student, upcomingSessions: [firstSession] }] }))
      .mockResolvedValueOnce(jsonResponse(200, { message: 'Session cancelled.', case: 'free', lateCancellationsRemaining: 3 }))
      .mockResolvedValueOnce(jsonResponse(200, { phoneNumber: '+15555550100', students: [{ ...student, upcomingSessions: [nextSession] }] }));

    renderWithMantine(<MemoryRouter><HomePage onLoggedOut={vi.fn()} onPhoneNumberLoaded={vi.fn()} /></MemoryRouter>);

    expect(await screen.findByText('With Shabbar')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Manage' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel session' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel session' }));

    expect(await screen.findByText('With Ibrahim')).toBeInTheDocument();
    expect(screen.queryByText('With Shabbar')).not.toBeInTheDocument();
    expect(screen.getByText("Session cancelled. You'll receive a confirmation text shortly.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual(['/api/students', '/api/students/Isaac%20SAT/sessions/first/cancel', '/api/students']);
    vi.useRealTimers();
  });
});
