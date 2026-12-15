import { CURRENCY, LOCALE, HISTORY_FIRST_MONTH } from './constants';

export function formatCurrency(amount: number): string {
  return new Intl.NumberFormat(LOCALE, { style: 'currency', currency: CURRENCY }).format(amount);
}

export function formatBalance(balance: number): string {
  const amount = formatCurrency(balance);
  return balance > 0 ? `${amount} owed` : amount;
}

export function formatSessionDate(utcStart: string, timeZone: string): string {
  return new Intl.DateTimeFormat(LOCALE, { weekday: 'short', month: 'short', day: 'numeric', timeZone }).format(new Date(utcStart));
}

export function formatSessionTime(utcStart: string, utcEnd: string, timeZone: string): string {
  const start = new Intl.DateTimeFormat(LOCALE, { hour: 'numeric', minute: '2-digit', timeZone }).format(new Date(utcStart));
  const end = new Intl.DateTimeFormat(LOCALE, { hour: 'numeric', minute: '2-digit', timeZone, timeZoneName: 'short' }).format(new Date(utcEnd));
  return `${start} – ${end}`;
}

export function formatDayMonth(isoDate: string): string {
  return new Intl.DateTimeFormat(LOCALE, { month: 'short', day: 'numeric', timeZone: 'UTC' }).format(new Date(`${isoDate}T00:00:00Z`));
}

export function formatWeekRange(weekStart: string, weekEnd: string): string {
  return `${formatDayMonth(weekStart)} – ${formatDayMonth(weekEnd)}`;
}

export function monthKeyInTimeZone(isoTimestamp: string, timeZone: string): string {
  const parts = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', timeZone }).formatToParts(new Date(isoTimestamp));
  const year = parts.find((part) => part.type === 'year')!.value;
  const month = parts.find((part) => part.type === 'month')!.value;
  return `${year}-${month}`;
}

export function monthKeyOfDate(isoDate: string): string {
  return isoDate.slice(0, 7);
}

export function formatMonthKey(monthKey: string): string {
  return new Intl.DateTimeFormat(LOCALE, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${monthKey}-01T00:00:00Z`));
}

export function monthKeysUpTo(currentMonthKey: string): string[] {
  const keys: string[] = [];
  let [year, month] = currentMonthKey.split('-').map(Number);
  const [firstYear, firstMonth] = HISTORY_FIRST_MONTH.split('-').map(Number);
  while (year > firstYear || (year === firstYear && month >= firstMonth)) {
    keys.push(`${year}-${String(month).padStart(2, '0')}`);
    month -= 1;
    if (month === 0) {
      month = 12;
      year -= 1;
    }
  }
  return keys;
}
