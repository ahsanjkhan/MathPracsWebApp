import { fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import UpcomingSessionList from './UpcomingSessionList';
import { renderWithMantine } from './test/render';

function jsonResponse(status: number, body: object) {
  return new Response(JSON.stringify(body), { status });
}

const farSession = { sessionId: 'far_20261221T000000Z', utcStart: '2026-12-21T00:00:00Z', utcEnd: '2026-12-21T01:00:00Z', isDemo: false, tutorName: null };
const soonSession = { sessionId: 'soon_20261220T130000Z', utcStart: '2026-12-20T13:00:00Z', utcEnd: '2026-12-20T14:00:00Z', isDemo: false, tutorName: null };
const soonDemo = { ...soonSession, sessionId: 'demo_20261220T130000Z', isDemo: true };

function renderList(sessions = [farSession], lateCancellationsRemaining = 3, onLoggedOut = vi.fn()) {
  renderWithMantine(
    <UpcomingSessionList
      studentName="Isaac SAT"
      sessions={sessions}
      timeZone="America/Chicago"
      lateCancellationsRemaining={lateCancellationsRemaining}
      onLoggedOut={onLoggedOut}
    />,
  );
}

async function openCancelStep() {
  fireEvent.click(screen.getByRole('button', { name: 'Manage' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel session' }));
}

async function openAndConfirm() {
  await openCancelStep();
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel session' }));
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-12-20T12:00:00Z'));
});

afterEach(() => {
  vi.useRealTimers();
});

describe('UpcomingSessionList', () => {
  it('opens Manage session with Reschedule greyed out and the cost under Cancel session', async () => {
    renderList();

    fireEvent.click(screen.getByRole('button', { name: 'Manage' }));

    expect(await screen.findByText('Manage session')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reschedule' })).toBeDisabled();
    expect(screen.getByText('Coming soon. Message us to reschedule.')).toBeInTheDocument();
    expect(screen.getByText('Free')).toBeInTheDocument();
    expect(screen.queryByText(/at least 3 hours away/)).not.toBeInTheDocument();
  });

  it('says Fee applies in Manage session when the fee applies', async () => {
    renderList([soonSession], 0);

    fireEvent.click(screen.getByRole('button', { name: 'Manage' }));

    expect(await screen.findByText('Fee applies')).toBeInTheDocument();
  });

  it('shows the courtesy cancellations used with the courtesy notice', async () => {
    renderList([soonSession], 2);

    await openCancelStep();

    expect(await screen.findByText('Courtesy cancellations used: 1 of 3')).toBeInTheDocument();
  });

  it('shows all courtesy cancellations used with the fee notice', async () => {
    renderList([soonSession], 0);

    await openCancelStep();

    expect(await screen.findByText('Courtesy cancellations used: 3 of 3')).toBeInTheDocument();
  });

  it('does not show the courtesy counter for a free cancel', async () => {
    renderList();

    await openCancelStep();

    await screen.findByText(/at least 3 hours away/);
    expect(screen.queryByText(/Courtesy cancellations used/)).not.toBeInTheDocument();
  });

  it('shows the free notice for a session 3+ hours away', async () => {
    renderList();

    await openCancelStep();
    expect(await screen.findByText("You can cancel this session free of charge since it's at least 3 hours away.")).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'https://mathpracs.com/terms-of-service' })).toBeInTheDocument();
  });

  it('shows the demo notice for a demo', async () => {
    renderList([soonDemo], 0);

    await openCancelStep();
    expect(await screen.findByText('Demo sessions can be cancelled free of charge at any time.')).toBeInTheDocument();
  });

  it('shows the courtesy notice under 3 hours away while courtesy cancels remain', async () => {
    renderList([soonSession], 1);

    await openCancelStep();
    expect(await screen.findByText(/As a limited-time courtesy/)).toBeInTheDocument();
  });

  it('shows the fee notice under 3 hours away with no courtesy cancels left', async () => {
    renderList([soonSession], 0);

    await openCancelStep();
    expect(await screen.findByText(/a 50% fee will apply/)).toBeInTheDocument();
  });

  it('posts the shown case, removes the row and says the session was cancelled', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(200, { message: 'Session cancelled.', case: 'free', lateCancellationsRemaining: 3 }));
    renderList();

    await openAndConfirm();

    expect(await screen.findByText('Session cancelled.')).toBeInTheDocument();
    expect(screen.getByText('No upcoming sessions')).toBeInTheDocument();
    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toBe('/api/students/Isaac%20SAT/sessions/far_20261221T000000Z/cancel');
    expect(options).toEqual({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"case":"free"}' });
  });

  it('mentions the fee after a fee cancel', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(200, { message: 'Session cancelled.', case: 'fee', lateCancellationsRemaining: 0 }));
    renderList([soonSession], 0);

    await openAndConfirm();

    expect(await screen.findByText('Session cancelled. A 50% fee applies.')).toBeInTheDocument();
  });

  it('shows the new notice when the terms changed and posts the new case on retry', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        jsonResponse(409, {
          message: 'The cancellation terms for this session have changed. Please review them and try again.',
          case: 'fee',
          lateCancellationsRemaining: 0,
        }),
      )
      .mockResolvedValueOnce(jsonResponse(200, { message: 'Session cancelled.', case: 'fee', lateCancellationsRemaining: 0 }));
    renderList([soonSession], 1);

    await openAndConfirm();

    expect(await screen.findByText('The cancellation terms for this session have changed. Please review them and try again.')).toBeInTheDocument();
    expect(screen.getByText(/a 50% fee will apply/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel session' }));
    expect(await screen.findByText('Session cancelled. A 50% fee applies.')).toBeInTheDocument();
    expect(fetchMock.mock.calls[1][1]).toMatchObject({ body: '{"case":"fee"}' });
  });

  it('shows the message with only Close when the session was already cancelled, then removes the row', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(410, { message: 'This session was already cancelled.' }));
    renderList();

    await openAndConfirm();

    expect(await screen.findByText('This session was already cancelled.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cancel session' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.getByText('No upcoming sessions')).toBeInTheDocument());
  });

  it('shows the message with only Close when the session is no longer scheduled', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(404, { message: 'This session is no longer scheduled.' }));
    renderList();

    await openAndConfirm();

    expect(await screen.findByText('This session is no longer scheduled.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Close' })).toBeInTheDocument();
  });

  it('shows the generic error with only Close when a 404 has no message', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(404, {}));
    renderList();

    await openAndConfirm();

    expect(await screen.findByText('Something went wrong. Please try again later.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Close' })).toBeInTheDocument();
  });

  it('keeps both buttons and shows a generic error when the cancel fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(500, { message: 'Something went wrong. Please try again later.' }));
    renderList();

    await openAndConfirm();

    expect(await screen.findByText('Something went wrong. Please try again later.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancel session' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Keep session' })).toBeInTheDocument();
  });

  it('refreshes the login once on 401 and logs out if that fails', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse(401, {}))
      .mockResolvedValueOnce(jsonResponse(401, {}));
    const onLoggedOut = vi.fn();
    renderList([farSession], 3, onLoggedOut);

    await openAndConfirm();

    await waitFor(() => expect(onLoggedOut).toHaveBeenCalled());
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual(['/api/students/Isaac%20SAT/sessions/far_20261221T000000Z/cancel', '/api/login/refresh']);
  });

  it('cannot be closed while the cancel is being sent', async () => {
    vi.spyOn(globalThis, 'fetch').mockReturnValue(new Promise(() => {}));
    renderList();

    await openCancelStep();
    await screen.findByText(/at least 3 hours away/);
    expect(document.querySelector('.mantine-Modal-close')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel session' }));

    await waitFor(() => expect(document.querySelector('.mantine-Modal-close')).not.toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Keep session' })).toBeDisabled();
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('keeps the session when Keep session is tapped', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch');
    renderList();

    await openCancelStep();
    fireEvent.click(await screen.findByRole('button', { name: 'Keep session' }));

    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Manage' })).toBeInTheDocument();
  });
});
