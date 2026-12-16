import { useEffect, useState } from 'react';
import { Alert, Button, Center, Group, Loader, Stack, Text, Title } from '@mantine/core';
import { parsePhoneNumberFromString } from 'libphonenumber-js';
import { getJson } from './api';
import { logout } from './auth';
import { API_PATH_STUDENTS, HTTP_STATUS_UNAUTHORIZED, MESSAGE_UNKNOWN_ERROR } from './constants';
import StudentSection, { StudentSummary } from './StudentSection';

export default function HomePage({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [students, setStudents] = useState<StudentSummary[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [phoneNumber, setPhoneNumber] = useState('');
  const displayPhoneNumber = parsePhoneNumberFromString(phoneNumber)?.formatInternational() ?? phoneNumber;

  useEffect(() => {
    async function loadStudents() {
      const { status, data } = await getJson(API_PATH_STUDENTS);
      if (status === HTTP_STATUS_UNAUTHORIZED) {
        onLoggedOut();
        return;
      }
      if (status !== 200) {
        setLoadFailed(true);
        return;
      }
      setPhoneNumber(data.phoneNumber as string);
      setStudents(data.students as StudentSummary[]);
    }
    loadStudents().catch(() => setLoadFailed(true));
  }, [onLoggedOut]);

  async function logOut() {
    setLoggingOut(true);
    await logout();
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
          {phoneNumber && (
            <Text size="sm" c="dimmed">
              Logged in as {displayPhoneNumber}
            </Text>
          )}
        </Stack>
        <Button variant="outline" loading={loggingOut} onClick={logOut}>
          Log out
        </Button>
      </Group>
      {content}
    </Stack>
  );
}
