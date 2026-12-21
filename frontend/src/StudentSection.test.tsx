import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import StudentSection, { StudentSummary } from './StudentSection';
import { MemoryRouter } from 'react-router-dom';
import { renderWithMantine } from './test/render';

const student: StudentSummary = {
  studentName: 'Isaac SAT',
  balance: 120,
  timezone: 'America/Chicago',
  docUrl: 'https://docs.google.com/document/d/isaac-doc/edit',
  paymentDocUrl: 'https://docs.google.com/document/d/ahsan-payments/edit',
  lateCancellationsRemaining: 3,
  upcomingSessions: [
    { sessionId: 'event1_20261216T000000Z', utcStart: '2026-12-16T00:00:00+00:00', utcEnd: '2026-12-16T01:00:00+00:00', isDemo: false, tutorName: 'Ibrahim' },
    { sessionId: 'event2_20261217T000000Z', utcStart: '2026-12-17T00:00:00+00:00', utcEnd: '2026-12-17T01:00:00+00:00', isDemo: true, tutorName: null },
  ],
};

describe('StudentSection', () => {
  it('shows the student, the amount owed and each session in the student timezone', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getByText('Isaac SAT')).toBeInTheDocument();
    expect(screen.getByText('Balance: $120.00 owed')).toBeInTheDocument();
    expect(screen.getByText('Tue, Dec 15')).toBeInTheDocument();
    expect(screen.getByText('Wed, Dec 16')).toBeInTheDocument();
    expect(screen.getAllByText('6:00 PM – 7:00 PM CST')).toHaveLength(2);
  });

  it('shows the Demo badge only on demo sessions', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getAllByText('Demo')).toHaveLength(1);
  });

  it('shows a zero balance without the word owed', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={{ ...student, balance: 0 }} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getByText('Balance: $0.00')).toBeInTheDocument();
  });

  it('explains when charges and payments appear when the balance info icon is tapped', async () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    const note = "Charges are added every Sunday for the previous week. Payments appear once we've received them.";
    expect(screen.queryByText(note)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'About your balance' }));
    expect(await screen.findByText(note)).toBeInTheDocument();
  });

  it('says there are no upcoming sessions when there are none', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={{ ...student, upcomingSessions: [] }} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getByText('No upcoming sessions')).toBeInTheDocument();
  });

  it('says there are no upcoming sessions when the student has no timezone', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={{ ...student, timezone: null }} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getByText('No upcoming sessions')).toBeInTheDocument();
    expect(screen.queryByText('Tue, Dec 15')).not.toBeInTheDocument();
  });

  it('shows the tutor badge only on sessions with a tutor name', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getAllByText('With Ibrahim')).toHaveLength(1);
  });

  it('shows the full tutor name in the badge', () => {
    renderWithMantine(
      <MemoryRouter>
        <StudentSection student={{ ...student, upcomingSessions: [{ ...student.upcomingSessions[0], tutorName: 'Shabbar' }] }} onLoggedOut={() => {}} />
      </MemoryRouter>,
    );

    expect(screen.getByText('With Shabbar')).toBeInTheDocument();
  });

  it('links to the student page with View all sessions and payments', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.getByText('View all sessions and payments').closest('a')).toHaveAttribute('href', '/students/Isaac%20SAT/upcoming');
  });

  it('opens the student\'s Google Doc in a new tab', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    const docLink = screen.getByText('Meeting Info & Homework').closest('a');
    expect(docLink).toHaveAttribute('href', 'https://docs.google.com/document/d/isaac-doc/edit');
    expect(docLink).toHaveAttribute('target', '_blank');
    expect(docLink).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it('shows no Google Doc button when the student has no doc', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={{ ...student, docUrl: null }} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.queryByText('Meeting Info & Homework')).not.toBeInTheDocument();
  });

  it('opens the payment collector\'s doc in a new tab with Make payment', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={student} onLoggedOut={() => {}} /></MemoryRouter>);

    const paymentLink = screen.getByText('Make payment').closest('a');
    expect(paymentLink).toHaveAttribute('href', 'https://docs.google.com/document/d/ahsan-payments/edit');
    expect(paymentLink).toHaveAttribute('target', '_blank');
    expect(paymentLink).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it('shows no Make payment button when there is no payment doc', () => {
    renderWithMantine(<MemoryRouter><StudentSection student={{ ...student, paymentDocUrl: null }} onLoggedOut={() => {}} /></MemoryRouter>);

    expect(screen.queryByText('Make payment')).not.toBeInTheDocument();
  });
});
