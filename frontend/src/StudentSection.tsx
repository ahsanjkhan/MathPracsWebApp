import { Button, Card, Divider, Group, Stack, Text, Title } from '@mantine/core';
import { IconChevronRight, IconFileText } from '@tabler/icons-react';
import { Link } from 'react-router-dom';
import { ICON_SIZE_SMALL, STUDENT_TAB_UPCOMING } from './constants';
import { formatBalance } from './format';
import SessionRow from './SessionRow';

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
  docUrl: string | null;
  upcomingSessions: UpcomingSession[];
}

export default function StudentSection({ student }: { student: StudentSummary }) {
  const timeZone = student.timezone;

  return (
    <Card>
      <Stack gap="sm">
        <Group justify="space-between" align="baseline">
          <Title order={3}>{student.studentName}</Title>
          <Text size="sm" c="dimmed">
            Balance: {formatBalance(student.balance)}
          </Text>
        </Group>
        <Text size="sm" c="dimmed">
          Next sessions
        </Text>
        {timeZone && student.upcomingSessions.length > 0 ? (
          <Stack gap={0}>
            {student.upcomingSessions.map((session) => (
              <SessionRow
                key={session.utcStart}
                utcStart={session.utcStart}
                utcEnd={session.utcEnd}
                timeZone={timeZone}
                isDemo={session.isDemo}
                tutorName={session.tutorName}
              />
            ))}
            <Divider />
          </Stack>
        ) : (
          <Text>No upcoming sessions</Text>
        )}
        <Stack gap="xs">
          <Button
            component={Link}
            to={`/students/${encodeURIComponent(student.studentName)}/${STUDENT_TAB_UPCOMING}`}
            variant="light"
            fullWidth
            rightSection={<IconChevronRight size={ICON_SIZE_SMALL} />}
          >
            View details
          </Button>
          {student.docUrl && (
            <Button
              component="a"
              href={student.docUrl}
              target="_blank"
              rel="noopener noreferrer"
              variant="default"
              fullWidth
              leftSection={<IconFileText size={ICON_SIZE_SMALL} />}
            >
              Google Doc
            </Button>
          )}
        </Stack>
      </Stack>
    </Card>
  );
}
