import { describe, expect, it } from 'vitest';
import { getCancellationCase } from './cancellation';

const now = new Date('2026-12-20T12:00:00Z');

describe('getCancellationCase', () => {
  it('is free when the session is exactly 3 hours away', () => {
    expect(getCancellationCase('2026-12-20T15:00:00Z', false, 0, now)).toBe('free');
  });

  it('is a courtesy cancel under 3 hours away while courtesy cancels remain', () => {
    expect(getCancellationCase('2026-12-20T14:59:00Z', false, 1, now)).toBe('courtesy');
  });

  it('has the fee under 3 hours away with no courtesy cancels left', () => {
    expect(getCancellationCase('2026-12-20T14:59:00Z', false, 0, now)).toBe('fee');
  });

  it('is always free for demos', () => {
    expect(getCancellationCase('2026-12-20T12:30:00Z', true, 0, now)).toBe('free');
  });
});
