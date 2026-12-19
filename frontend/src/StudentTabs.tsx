import { useMemo, useState } from 'react';
import { Alert, Box, Center, Divider, Group, Loader, Paper, Stack, Text } from '@mantine/core';
import { IconInfoCircle } from '@tabler/icons-react';
import { ENTRY_TYPE_CHARGE, ICON_SIZE_SMALL, MESSAGE_PAYMENTS_UPDATE_NOTE, MESSAGE_UNKNOWN_ERROR, SESSION_KIND_DEMO, SESSION_KIND_NO_SHOW } from './constants';
import MakePaymentButton from './MakePaymentButton';
import {
  formatBalance,
  formatCurrency,
  formatMonthKey,
  formatSessionDate,
  formatWeekRange,
  monthKeyInTimeZone,
  monthKeyOfDate,
  monthKeysUpTo,
} from './format';
import MonthControl from './MonthControl';
import SessionRow from './SessionRow';
import { UpcomingSession } from './StudentSection';

export interface UpcomingSessionsResponse {
  phoneNumber: string;
  timezone: string | null;
  docUrl: string | null;
  sessions: UpcomingSession[];
}

export interface PastSession {
  utcStart: string;
  utcEnd: string;
  kind: string;
  tutorName: string | null;
}

export interface SessionHistoryResponse {
  timezone: string | null;
  sessions: PastSession[];
}

export interface PaymentEntry {
  type: string;
  amount: number;
  weekStart?: string;
  weekEnd?: string;
  timestamp?: string;
}

export interface PaymentsResponse {
  timezone: string;
  balance: number;
  paymentDocUrl: string | null;
  entries: PaymentEntry[];
}

function LoadState({ loadFailed }: { loadFailed: boolean }) {
  return loadFailed ? (
    <Alert color="red" variant="light">
      {MESSAGE_UNKNOWN_ERROR}
    </Alert>
  ) : (
    <Center>
      <Loader />
    </Center>
  );
}

export function UpcomingTab({ data, loadFailed }: { data: UpcomingSessionsResponse | null; loadFailed: boolean }) {
  if (!data) {
    return <LoadState loadFailed={loadFailed} />;
  }
  const timeZone = data.timezone;
  if (!timeZone || data.sessions.length === 0) {
    return <Text>No upcoming sessions</Text>;
  }
  return (
    <Stack gap={0}>
      {data.sessions.map((session) => (
        <SessionRow
          key={session.utcStart}
          utcStart={session.utcStart}
          utcEnd={session.utcEnd}
          timeZone={timeZone}
          isDemo={session.isDemo}
          tutorName={session.tutorName}
        />
      ))}
    </Stack>
  );
}

function useMonthSelection(timeZone: string) {
  const months = useMemo(() => monthKeysUpTo(monthKeyInTimeZone(new Date().toISOString(), timeZone)), [timeZone]);
  const [month, setMonth] = useState(months[0]);
  return { months, month, setMonth };
}

function SessionHistoryList({ data }: { data: SessionHistoryResponse & { timezone: string } }) {
  const timeZone = data.timezone;
  const { months, month, setMonth } = useMonthSelection(timeZone);
  const sessions = data.sessions.filter((session) => monthKeyInTimeZone(session.utcStart, timeZone) === month);

  return (
    <Stack gap="sm">
      <MonthControl months={months} value={month} onChange={setMonth} />
      {sessions.length === 0 ? (
        <Text c="dimmed">No sessions in {formatMonthKey(month)}</Text>
      ) : (
        <Stack gap={0}>
          {sessions.map((session) => (
            <SessionRow
              key={session.utcStart}
              utcStart={session.utcStart}
              utcEnd={session.utcEnd}
              timeZone={timeZone}
              isDemo={session.kind === SESSION_KIND_DEMO}
              isNoShow={session.kind === SESSION_KIND_NO_SHOW}
              isCompleted={session.kind !== SESSION_KIND_NO_SHOW}
              tutorName={session.tutorName}
            />
          ))}
        </Stack>
      )}
    </Stack>
  );
}

export function HistoryTab({ data, loadFailed }: { data: SessionHistoryResponse | null; loadFailed: boolean }) {
  if (!data) {
    return <LoadState loadFailed={loadFailed} />;
  }
  if (!data.timezone) {
    return <Text>No past sessions</Text>;
  }
  return <SessionHistoryList data={{ ...data, timezone: data.timezone }} />;
}

function entryMonth(entry: PaymentEntry, timeZone: string): string {
  return entry.type === ENTRY_TYPE_CHARGE ? monthKeyOfDate(entry.weekEnd!) : monthKeyInTimeZone(entry.timestamp!, timeZone);
}

export function PaymentsTab({ data, loadFailed }: { data: PaymentsResponse | null; loadFailed: boolean }) {
  if (!data) {
    return <LoadState loadFailed={loadFailed} />;
  }
  return <PaymentsList data={data} />;
}

function PaymentsList({ data }: { data: PaymentsResponse }) {
  const { months, month, setMonth } = useMonthSelection(data.timezone);
  const entries = data.entries.filter((entry) => entryMonth(entry, data.timezone) === month);

  return (
    <Stack gap="sm">
      <Paper withBorder radius="md" p="sm">
        <Text size="sm" c="dimmed">
          Current balance
        </Text>
        <Text size="xl" fw={600}>
          {formatBalance(data.balance)}
        </Text>
        {data.paymentDocUrl && (
          <Box mt="xs">
            <MakePaymentButton paymentDocUrl={data.paymentDocUrl} />
          </Box>
        )}
      </Paper>
      <Text size="xs" c="dimmed">
        <IconInfoCircle size={ICON_SIZE_SMALL} /> {MESSAGE_PAYMENTS_UPDATE_NOTE}
      </Text>
      <MonthControl months={months} value={month} onChange={setMonth} />
      {entries.length === 0 ? (
        <Text c="dimmed">No charges or payments in {formatMonthKey(month)}</Text>
      ) : (
        <Stack gap={0}>
          {entries.map((entry, index) => {
            const isCharge = entry.type === ENTRY_TYPE_CHARGE;
            return (
              <Box key={`${entry.type}-${entry.timestamp ?? entry.weekStart}-${index}`}>
                <Divider />
                <Group justify="space-between" wrap="nowrap" py="xs">
                  <Stack gap={0}>
                    <Text>{isCharge ? 'Weekly charge' : 'Payment received'}</Text>
                    <Text size="sm" c="dimmed">
                      {isCharge ? formatWeekRange(entry.weekStart!, entry.weekEnd!) : formatSessionDate(entry.timestamp!, data.timezone)}
                    </Text>
                  </Stack>
                  <Text fw={600} c={isCharge ? undefined : 'green.7'}>
                    {isCharge ? formatCurrency(entry.amount) : `−${formatCurrency(entry.amount)}`}
                  </Text>
                </Group>
              </Box>
            );
          })}
        </Stack>
      )}
    </Stack>
  );
}
