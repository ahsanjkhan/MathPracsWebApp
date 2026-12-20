import { CANCELLATION_CASE_COURTESY, CANCELLATION_CASE_FEE, CANCELLATION_CASE_FREE, FREE_CANCELLATION_HOURS, MILLISECONDS_PER_HOUR } from './constants';

export function getCancellationCase(utcStart: string, isDemo: boolean, lateCancellationsRemaining: number, now: Date = new Date()): string {
  const hoursAway = (new Date(utcStart).getTime() - now.getTime()) / MILLISECONDS_PER_HOUR;
  if (isDemo || hoursAway >= FREE_CANCELLATION_HOURS) {
    return CANCELLATION_CASE_FREE;
  }
  return lateCancellationsRemaining > 0 ? CANCELLATION_CASE_COURTESY : CANCELLATION_CASE_FEE;
}
