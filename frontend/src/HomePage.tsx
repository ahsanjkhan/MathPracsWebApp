import { useEffect, useState } from 'react';
import { Alert, Button, Center, Group, Loader, Stack, Text, Title } from '@mantine/core';
import { parsePhoneNumberFromString } from 'libphonenumber-js';
import { getJson } from './api';
import { AuthState, clearAuth, logout, restoreAuth } from './auth';
import { API_PATH_STUDENTS, HTTP_STATUS_UNAUTHORIZED, MESSAGE_UNKNOWN_ERROR } from './constants';
import StudentSection, { StudentSummary } from './StudentSection';

export default function HomePage({ apiUrl, auth, onLoggedOut }: { apiUrl: string; auth: AuthState; onLoggedOut: () => void }) {
  const [students, setStudents] = useState<StudentSummary[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const displayPhoneNumber = parsePhoneNumberFromString(auth.phoneNumber)?.formatInternational() ?? auth.phoneNumber;

  useEffect(() => {
    async function loadStudents() {
      const currentAuth = await restoreAuth(apiUrl);
      if (!currentAuth) {
        onLoggedOut();
        return;
      }
      const { status, data } = await getJson(apiUrl, API_PATH_STUDENTS, currentAuth.idToken);
      if (status === HTTP_STATUS_UNAUTHORIZED) {
        clearAuth();
        onLoggedOut();
        return;
      }
      if (status !== 200) {
        setLoadFailed(true);
        return;
      }
      setStudents(data.students as StudentSummary[]);
    }
    loadStudents().catch(() => setLoadFailed(true));
  }, [apiUrl, onLoggedOut]);

  async function logOut() {
    setLoggingOut(true);
    await logout(apiUrl, auth);
    onLoggedOut();
  }

  let content;
  if (loadFailed) {
    content = (
      <Alert color="red" variant="light">
        {MESSAGE_UNKNOWN_ERROR}
      </Alert>
    );
  } else if (!students) {
    content = (
      <Center>
        <Loader />
      </Center>
    );
  } else {
    content = students.map((student) => <StudentSection key={student.studentName} student={student} />);
  }

  return (
    <Stack>
      <Group justify="space-between" align="center">
        <Stack gap={0}>
          <Title order={2}>MathPracs</Title>
          <Text size="sm" c="dimmed">
            Logged in as {displayPhoneNumber}
          </Text>
        </Stack>
        <Button variant="outline" loading={loggingOut} onClick={logOut}>
          Log out
        </Button>
      </Group>
      {content}
    </Stack>
  );
}
