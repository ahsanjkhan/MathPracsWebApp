import { Badge, Box, Card, Divider, Group, Stack, Text, Title } from '@mantine/core';
import { CURRENCY, LOCALE } from './constants';

export interface UpcomingSession {
  utcStart: string;
  utcEnd: string;
  isDemo: boolean;
  tutorName: string | null;
}

export interface StudentSummary {
  studentName: string;
  balance: number;
  timezone: string | null;
  upcomingSessions: UpcomingSession[];
}

function formatBalance(balance: number): string {
  const amount = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: CURRENCY }).format(balance);
  return balance > 0 ? `Balance: ${amount} owed` : `Balance: ${amount}`;
}

function formatSessionDate(utcStart: string, timeZone: string): string {
  return new Intl.DateTimeFormat(LOCALE, { weekday: 'short', month: 'short', day: 'numeric', timeZone }).format(new Date(utcStart));
}

function formatSessionTime(utcStart: string, utcEnd: string, timeZone: string): string {
  const start = new Intl.DateTimeFormat(LOCALE, { hour: 'numeric', minute: '2-digit', timeZone }).format(new Date(utcStart));
  const end = new Intl.DateTimeFormat(LOCALE, { hour: 'numeric', minute: '2-digit', timeZone, timeZoneName: 'short' }).format(new Date(utcEnd));
  return `${start} – ${end}`;
}

export default function StudentSection({ student }: { student: StudentSummary }) {
  const timeZone = student.timezone;

  return (
    <Card>
      <Stack gap="sm">
        <Group justify="space-between" align="baseline">
          <Title order={3}>{student.studentName}</Title>
          <Text size="sm" c="dimmed">
            {formatBalance(student.balance)}
          </Text>
        </Group>
        <Text size="sm" c="dimmed">
          Next sessions
        </Text>
        {timeZone && student.upcomingSessions.length > 0 ? (
          <Stack gap={0}>
            {student.upcomingSessions.map((session) => (
              <Box key={session.utcStart}>
                <Divider />
                <Group justify="space-between" align="flex-start" wrap="nowrap" py="xs">
                  <Stack gap={4} align="flex-start">
                    <Text>{formatSessionDate(session.utcStart, timeZone)}</Text>
                    {(session.isDemo || session.tutorName) && (
                      <Group gap="xs">
                        {session.isDemo && (
                          <Badge color="gold" variant="light">
                            Demo
                          </Badge>
                        )}
                        {session.tutorName && (
                          <Badge color="navy" variant="light">
                            With {session.tutorName}
                          </Badge>
                        )}
                      </Group>
                    )}
                  </Stack>
                  <Text c="dimmed" ta="right">
                    {formatSessionTime(session.utcStart, session.utcEnd, timeZone)}
                  </Text>
                </Group>
              </Box>
            ))}
          </Stack>
        ) : (
          <Text>No upcoming sessions</Text>
        )}
      </Stack>
    </Card>
  );
}
