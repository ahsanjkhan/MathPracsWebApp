import { useState } from 'react';
import { Alert, Anchor, Button, Group, Modal, Stack, Text } from '@mantine/core';
import { IconChevronRight } from '@tabler/icons-react';
import { postAuthorizedJson } from './api';
import { getCancellationCase } from './cancellation';
import {
  API_PATH_CANCEL,
  API_PATH_SESSIONS,
  API_PATH_STUDENTS,
  CANCELLATION_CASE_COURTESY,
  CANCELLATION_CASE_FEE,
  ICON_SIZE_SMALL,
  HTTP_STATUS_CONFLICT,
  HTTP_STATUS_GONE,
  HTTP_STATUS_NOT_FOUND,
  HTTP_STATUS_UNAUTHORIZED,
  LABEL_CANCEL_SESSION,
  LABEL_CLOSE,
  LABEL_COST_FEE,
  LABEL_COST_FREE,
  LABEL_COURTESY_CANCELLATIONS_USED,
  LABEL_KEEP_SESSION,
  LABEL_MANAGE,
  LABEL_RESCHEDULE,
  MAX_LATE_CANCELLATIONS,
  MESSAGE_RESCHEDULE_COMING_SOON,
  MESSAGE_UNKNOWN_ERROR,
  NOTICE_COURTESY,
  NOTICE_DEMO,
  NOTICE_FEE,
  NOTICE_FREE,
  NOTICE_TERMS_PREFIX,
  NOTICE_TERMS_SUFFIX,
  TERMS_OF_SERVICE_URL,
  TITLE_CANCEL_SESSION,
  TITLE_MANAGE_SESSION,
} from './constants';
import { formatSessionDate, formatSessionTime } from './format';
import { UpcomingSession } from './StudentSection';

export interface CancelSessionProps {
  studentName: string;
  session: UpcomingSession;
  timeZone: string;
  lateCancellationsRemaining: number;
  onCancelled: (sessionId: string, cancellationCase: string, lateCancellationsRemaining: number) => void;
  onGone: (sessionId: string) => void;
  onLateCancellationsRemainingChanged: (lateCancellationsRemaining: number) => void;
  onLoggedOut: () => void;
}

function noticeFor(cancellationCase: string, isDemo: boolean): string {
  if (cancellationCase === CANCELLATION_CASE_COURTESY) {
    return NOTICE_COURTESY;
  }
  if (cancellationCase === CANCELLATION_CASE_FEE) {
    return NOTICE_FEE;
  }
  return isDemo ? NOTICE_DEMO : NOTICE_FREE;
}

function cancelPath(studentName: string, sessionId: string): string {
  return `${API_PATH_STUDENTS}/${encodeURIComponent(studentName)}/${API_PATH_SESSIONS}/${encodeURIComponent(sessionId)}/${API_PATH_CANCEL}`;
}

export default function CancelSession({
  studentName,
  session,
  timeZone,
  lateCancellationsRemaining,
  onCancelled,
  onGone,
  onLateCancellationsRemainingChanged,
  onLoggedOut,
}: CancelSessionProps) {
  const [opened, setOpened] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [cancellationCase, setCancellationCase] = useState('');
  const [changedMessage, setChangedMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [goneMessage, setGoneMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function open() {
    setCancellationCase(getCancellationCase(session.utcStart, session.isDemo, lateCancellationsRemaining));
    setChangedMessage(null);
    setErrorMessage(null);
    setGoneMessage(null);
    setConfirming(false);
    setOpened(true);
  }

  function closeGone() {
    setOpened(false);
    onGone(session.sessionId);
  }

  async function cancel() {
    setSubmitting(true);
    setChangedMessage(null);
    setErrorMessage(null);
    try {
      const { status, data } = await postAuthorizedJson(cancelPath(studentName, session.sessionId), { case: cancellationCase });
      if (status === 200) {
        setOpened(false);
        onCancelled(session.sessionId, data.case as string, data.lateCancellationsRemaining as number);
      } else if (status === HTTP_STATUS_CONFLICT) {
        setCancellationCase(data.case as string);
        setChangedMessage(data.message ?? MESSAGE_UNKNOWN_ERROR);
        onLateCancellationsRemainingChanged(data.lateCancellationsRemaining as number);
      } else if (status === HTTP_STATUS_GONE || status === HTTP_STATUS_NOT_FOUND) {
        setGoneMessage(data.message ?? MESSAGE_UNKNOWN_ERROR);
      } else if (status === HTTP_STATUS_UNAUTHORIZED) {
        setOpened(false);
        onLoggedOut();
      } else {
        setErrorMessage(MESSAGE_UNKNOWN_ERROR);
      }
    } catch {
      setErrorMessage(MESSAGE_UNKNOWN_ERROR);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <Button size="xs" variant="outline" onClick={open}>
        {LABEL_MANAGE}
      </Button>
      <Modal
        opened={opened}
        onClose={goneMessage ? closeGone : () => setOpened(false)}
        title={confirming ? TITLE_CANCEL_SESSION : TITLE_MANAGE_SESSION}
        centered
        withCloseButton={!submitting}
        closeOnEscape={!submitting}
        closeOnClickOutside={!submitting}
      >
        <Stack gap="sm">
          <Stack gap={0}>
            <Text fw={600}>{formatSessionDate(session.utcStart, timeZone)}</Text>
            <Text>{formatSessionTime(session.utcStart, session.utcEnd, timeZone)}</Text>
          </Stack>
          {!confirming ? (
            <>
              <Stack gap={4}>
                <Button fullWidth disabled>
                  {LABEL_RESCHEDULE}
                </Button>
                <Text size="xs" c="dimmed" ta="center">
                  {MESSAGE_RESCHEDULE_COMING_SOON}
                </Text>
              </Stack>
              <Stack gap={4}>
                <Button fullWidth variant="default" rightSection={<IconChevronRight size={ICON_SIZE_SMALL} />} onClick={() => setConfirming(true)}>
                  {LABEL_CANCEL_SESSION}
                </Button>
                <Text size="xs" c="dimmed" ta="center">
                  {cancellationCase === CANCELLATION_CASE_FEE ? LABEL_COST_FEE : LABEL_COST_FREE}
                </Text>
              </Stack>
            </>
          ) : goneMessage ? (
            <>
              <Alert color="red" variant="light">
                {goneMessage}
              </Alert>
              <Group justify="flex-end">
                <Button variant="default" onClick={closeGone}>
                  {LABEL_CLOSE}
                </Button>
              </Group>
            </>
          ) : (
            <>
              {changedMessage && (
                <Alert color="gold" variant="light">
                  {changedMessage}
                </Alert>
              )}
              {errorMessage && (
                <Alert color="red" variant="light">
                  {errorMessage}
                </Alert>
              )}
              <Text>{noticeFor(cancellationCase, session.isDemo)}</Text>
              {(cancellationCase === CANCELLATION_CASE_COURTESY || cancellationCase === CANCELLATION_CASE_FEE) && (
                <Text size="sm">
                  {LABEL_COURTESY_CANCELLATIONS_USED} {MAX_LATE_CANCELLATIONS - lateCancellationsRemaining} of {MAX_LATE_CANCELLATIONS}
                </Text>
              )}
              <Text size="sm">
                {NOTICE_TERMS_PREFIX}
                <Anchor href={TERMS_OF_SERVICE_URL} target="_blank" rel="noopener noreferrer">
                  {TERMS_OF_SERVICE_URL}
                </Anchor>
                {NOTICE_TERMS_SUFFIX}
              </Text>
              <Group justify="flex-end">
                <Button variant="default" onClick={() => setOpened(false)} disabled={submitting}>
                  {LABEL_KEEP_SESSION}
                </Button>
                <Button color="red" onClick={cancel} loading={submitting}>
                  {LABEL_CANCEL_SESSION}
                </Button>
              </Group>
            </>
          )}
        </Stack>
      </Modal>
    </>
  );
}
