import { ActionIcon, Button, Card, Group, Popover, Stack, Text, Title } from '@mantine/core';
import { IconCash, IconChevronRight, IconFileText, IconInfoCircle } from '@tabler/icons-react';
import { Link } from 'react-router-dom';
import { BALANCE_INFO_POPOVER_WIDTH, ICON_SIZE_SMALL, LABEL_DOC_LINK, LABEL_MAKE_PAYMENT, MESSAGE_PAYMENTS_UPDATE_NOTE, STUDENT_TAB_PAYMENTS, STUDENT_TAB_UPCOMING } from './constants';
import { formatBalance } from './format';
import UpcomingSessionList from './UpcomingSessionList';

export interface UpcomingSession {
  sessionId: string;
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
  paymentDocUrl: string | null;
  lateCancellationsRemaining: number;
  upcomingSessions: UpcomingSession[];
}

export default function StudentSection({ student, onSessionRemoved, onLoggedOut }: { student: StudentSummary; onSessionRemoved?: () => void; onLoggedOut: () => void }) {
  const timeZone = student.timezone;

  return (
    <Card>
      <Stack gap="sm">
        <Group justify="space-between" align="baseline">
          <Title order={3}>{student.studentName}</Title>
          <Group gap={4} wrap="nowrap">
            <Text size="sm" c="dimmed">
              Balance: {formatBalance(student.balance)}
            </Text>
            <Popover width={BALANCE_INFO_POPOVER_WIDTH} position="bottom-end" withArrow shadow="md">
              <Popover.Target>
                <ActionIcon variant="subtle" color="gray" size="sm" aria-label="About your balance">
                  <IconInfoCircle size={ICON_SIZE_SMALL} />
                </ActionIcon>
              </Popover.Target>
              <Popover.Dropdown>
                <Text size="sm">{MESSAGE_PAYMENTS_UPDATE_NOTE}</Text>
              </Popover.Dropdown>
            </Popover>
          </Group>
        </Group>
        <Text size="sm" c="dimmed">
          Next session
        </Text>
        <UpcomingSessionList
          studentName={student.studentName}
          sessions={student.upcomingSessions}
          timeZone={timeZone}
          lateCancellationsRemaining={student.lateCancellationsRemaining}
          withBottomDivider
          onSessionRemoved={onSessionRemoved}
          onLoggedOut={onLoggedOut}
        />
        <Stack gap="xs">
          <Button
            component={Link}
            to={`/students/${encodeURIComponent(student.studentName)}/${STUDENT_TAB_UPCOMING}`}
            variant="light"
            fullWidth
            rightSection={<IconChevronRight size={ICON_SIZE_SMALL} />}
          >
            View all sessions
          </Button>
          {student.paymentDocUrl && (
            <Button
              component={Link}
              to={`/students/${encodeURIComponent(student.studentName)}/${STUDENT_TAB_PAYMENTS}`}
              variant="default"
              fullWidth
              leftSection={<IconCash size={ICON_SIZE_SMALL} />}
              rightSection={<IconChevronRight size={ICON_SIZE_SMALL} />}
            >
              {LABEL_MAKE_PAYMENT}
            </Button>
          )}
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
              {LABEL_DOC_LINK}
            </Button>
          )}
        </Stack>
      </Stack>
    </Card>
  );
}
