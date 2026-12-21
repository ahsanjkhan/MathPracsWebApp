import { useState } from 'react';
import { Alert, Divider, Stack, Text } from '@mantine/core';
import CancelSession from './CancelSession';
import { CANCELLATION_CASE_FEE, MESSAGE_SESSION_CANCELLED, MESSAGE_SESSION_CANCELLED_FEE } from './constants';
import SessionRow from './SessionRow';
import { UpcomingSession } from './StudentSection';

export interface UpcomingSessionListProps {
  studentName: string;
  sessions: UpcomingSession[];
  timeZone: string | null;
  lateCancellationsRemaining: number;
  withBottomDivider?: boolean;
  onSessionRemoved?: () => void;
  onLoggedOut: () => void;
}

export default function UpcomingSessionList({
  studentName,
  sessions,
  timeZone,
  lateCancellationsRemaining,
  withBottomDivider = false,
  onSessionRemoved,
  onLoggedOut,
}: UpcomingSessionListProps) {
  const [removedSessionIds, setRemovedSessionIds] = useState<string[]>([]);
  const [remaining, setRemaining] = useState(lateCancellationsRemaining);
  const [cancelledMessage, setCancelledMessage] = useState<string | null>(null);
  const shownSessions = sessions.filter((session) => !removedSessionIds.includes(session.sessionId));

  function removeSession(sessionId: string) {
    setRemovedSessionIds((ids) => [...ids, sessionId]);
    onSessionRemoved?.();
  }

  function handleCancelled(sessionId: string, cancellationCase: string, newRemaining: number) {
    removeSession(sessionId);
    setRemaining(newRemaining);
    setCancelledMessage(cancellationCase === CANCELLATION_CASE_FEE ? MESSAGE_SESSION_CANCELLED_FEE : MESSAGE_SESSION_CANCELLED);
  }

  return (
    <Stack gap="sm">
      {cancelledMessage && (
        <Alert color="green" variant="light" withCloseButton onClose={() => setCancelledMessage(null)}>
          {cancelledMessage}
        </Alert>
      )}
      {timeZone && shownSessions.length > 0 ? (
        <Stack gap={0}>
          {shownSessions.map((session) => (
            <SessionRow
              key={session.sessionId}
              utcStart={session.utcStart}
              utcEnd={session.utcEnd}
              timeZone={timeZone}
              isDemo={session.isDemo}
              tutorName={session.tutorName}
              action={
                <CancelSession
                  studentName={studentName}
                  session={session}
                  timeZone={timeZone}
                  lateCancellationsRemaining={remaining}
                  onCancelled={handleCancelled}
                  onGone={removeSession}
                  onLateCancellationsRemainingChanged={setRemaining}
                  onLoggedOut={onLoggedOut}
                />
              }
            />
          ))}
          {withBottomDivider && <Divider />}
        </Stack>
      ) : (
        <Text>No upcoming sessions</Text>
      )}
    </Stack>
  );
}
