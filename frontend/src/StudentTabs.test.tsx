import { screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { HistoryTab, PaymentsTab } from './StudentTabs';
import { renderWithMantine } from './test/render';

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-12-15T18:00:00Z'));
});

afterEach(() => {
  vi.useRealTimers();
});

describe('HistoryTab', () => {
  const history = {
    timezone: 'America/Chicago',
    sessions: [
      { utcStart: '2026-12-11T00:00:00+00:00', utcEnd: '2026-12-11T01:00:00+00:00', kind: 'regular', tutorName: 'Ibrahim' },
      { utcStart: '2026-12-09T00:00:00+00:00', utcEnd: '2026-12-09T01:00:00+00:00', kind: 'noShow', tutorName: 'Ibrahim' },
      { utcStart: '2026-12-05T00:00:00+00:00', utcEnd: '2026-12-05T01:00:00+00:00', kind: 'demo', tutorName: null },
      { utcStart: '2026-11-20T00:00:00+00:00', utcEnd: '2026-11-20T01:00:00+00:00', kind: 'regular', tutorName: 'Ibrahim' },
    ],
  };

  it('opens on the current month and shows only that month', () => {
    renderWithMantine(<HistoryTab data={history} loadFailed={false} />);

    expect(screen.getByDisplayValue('December 2026')).toBeInTheDocument();
    expect(screen.getByText('Thu, Dec 10')).toBeInTheDocument();
    expect(screen.queryByText('Thu, Nov 19')).not.toBeInTheDocument();
  });

  it('shows a Completed badge on completed sessions, and No-show and Demo badges', () => {
    renderWithMantine(<HistoryTab data={history} loadFailed={false} />);

    expect(screen.getAllByText('Completed')).toHaveLength(2);
    expect(screen.getAllByText('No-show')).toHaveLength(1);
    expect(screen.getAllByText('Demo')).toHaveLength(1);
  });

  it('says there are no past sessions when the student has no timezone', () => {
    renderWithMantine(<HistoryTab data={{ timezone: null, sessions: [] }} loadFailed={false} />);

    expect(screen.getByText('No past sessions')).toBeInTheDocument();
  });
});

describe('PaymentsTab', () => {
  const payments = {
    timezone: 'America/Chicago',
    balance: 120,
    paymentDocUrl: 'https://docs.google.com/document/d/ahsan-payments/edit',
    entries: [
      { type: 'charge', reason: 'weekly_charge', amount: 90, weekStart: '2026-12-06', weekEnd: '2026-12-12' },
      { type: 'payment', reason: 'payment', amount: 120, timestamp: '2026-12-09T15:30:00+00:00' },
      { type: 'charge', reason: 'weekly_charge', amount: 120, weekStart: '2026-11-29', weekEnd: '2026-12-05' },
      { type: 'charge', reason: 'weekly_charge', amount: 60, weekStart: '2026-11-22', weekEnd: '2026-11-28' },
    ],
  };

  it('shows the balance and lists a week that crosses months under the month it ends', () => {
    renderWithMantine(<PaymentsTab data={payments} loadFailed={false} />);

    expect(screen.getByText('$120.00 owed')).toBeInTheDocument();
    expect(screen.getByText('Dec 6 – Dec 12')).toBeInTheDocument();
    expect(screen.getByText('Nov 29 – Dec 5')).toBeInTheDocument();
    expect(screen.queryByText('Nov 22 – Nov 28')).not.toBeInTheDocument();
  });

  it('explains when charges and payments appear', () => {
    renderWithMantine(<PaymentsTab data={payments} loadFailed={false} />);

    expect(screen.getByText("Charges are added every Sunday for the previous week. Payments appear once we've received them.")).toBeInTheDocument();
  });

  it('shows payments as negative amounts with their date', () => {
    renderWithMantine(<PaymentsTab data={payments} loadFailed={false} />);

    expect(screen.getByText('Payment received')).toBeInTheDocument();
    expect(screen.getByText('Wed, Dec 9')).toBeInTheDocument();
    expect(screen.getByText('−$120.00')).toBeInTheDocument();
  });

  it('labels corrections, promos and balance adjustments by their reason, with their date and direction', () => {
    const adjustments = [
      { type: 'payment', reason: 'correction', amount: 25, timestamp: '2026-12-14T18:00:00+00:00' },
      { type: 'charge', reason: 'correction', amount: 15, timestamp: '2026-12-11T18:00:00+00:00' },
      { type: 'payment', reason: 'promo', amount: 5, timestamp: '2026-12-10T18:00:00+00:00' },
      { type: 'payment', reason: 'balance_adjustment', amount: 45, timestamp: '2026-12-08T18:00:00+00:00' },
    ];
    renderWithMantine(<PaymentsTab data={{ ...payments, entries: adjustments }} loadFailed={false} />);

    expect(screen.getAllByText('Billing correction')).toHaveLength(2);
    expect(screen.getByText('−$25.00')).toBeInTheDocument();
    expect(screen.getByText('$15.00')).toBeInTheDocument();
    expect(screen.getByText('Fri, Dec 11')).toBeInTheDocument();
    expect(screen.getByText('Promo credit')).toBeInTheDocument();
    expect(screen.getByText('−$5.00')).toBeInTheDocument();
    expect(screen.getByText('Balance adjustment')).toBeInTheDocument();
    expect(screen.getByText('−$45.00')).toBeInTheDocument();
    expect(screen.queryByText('Payment received')).not.toBeInTheDocument();
  });

  it('opens the payment collector\'s doc in a new tab with Make payment', () => {
    renderWithMantine(<PaymentsTab data={payments} loadFailed={false} />);

    const paymentLink = screen.getByText('Make payment').closest('a');
    expect(paymentLink).toHaveAttribute('href', 'https://docs.google.com/document/d/ahsan-payments/edit');
    expect(paymentLink).toHaveAttribute('target', '_blank');
  });

  it('shows no Make payment button when there is no payment doc', () => {
    renderWithMantine(<PaymentsTab data={{ ...payments, paymentDocUrl: null }} loadFailed={false} />);

    expect(screen.queryByText('Make payment')).not.toBeInTheDocument();
  });
});
