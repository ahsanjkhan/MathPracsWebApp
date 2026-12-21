import { useCallback, useEffect, useState } from 'react';
import { Alert, Center, Loader, Stack } from '@mantine/core';
import { getJson } from './api';
import { API_PATH_STUDENTS, HTTP_STATUS_UNAUTHORIZED, MESSAGE_UNKNOWN_ERROR } from './constants';
import StudentSection, { StudentSummary } from './StudentSection';

export default function HomePage({ onLoggedOut, onPhoneNumberLoaded }: { onLoggedOut: () => void; onPhoneNumberLoaded: (phoneNumber: string) => void }) {
  const [students, setStudents] = useState<StudentSummary[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);

  const loadStudents = useCallback(() => {
    async function load() {
      const { status, data } = await getJson(API_PATH_STUDENTS);
      if (status === HTTP_STATUS_UNAUTHORIZED) {
        onLoggedOut();
        return;
      }
      if (status !== 200) {
        setLoadFailed(true);
        return;
      }
      onPhoneNumberLoaded(data.phoneNumber as string);
      setStudents(data.students as StudentSummary[]);
    }
    load().catch(() => setLoadFailed(true));
  }, [onLoggedOut, onPhoneNumberLoaded]);

  useEffect(() => {
    loadStudents();
  }, [loadStudents]);

  if (loadFailed) {
    return (
      <Alert color="red" variant="light">
        {MESSAGE_UNKNOWN_ERROR}
      </Alert>
    );
  }
  if (!students) {
    return (
      <Center>
        <Loader />
      </Center>
    );
  }
  return <Stack>{students.map((student) => <StudentSection key={student.studentName} student={student} onSessionRemoved={loadStudents} onLoggedOut={onLoggedOut} />)}</Stack>;
}
