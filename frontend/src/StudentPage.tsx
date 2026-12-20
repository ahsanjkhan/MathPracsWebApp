import { useEffect } from 'react';
import { Alert, Anchor, Card, Center, Loader, Stack, Tabs, Text, Title } from '@mantine/core';
import { IconArrowLeft, IconFileText } from '@tabler/icons-react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  API_PATH_PAYMENTS,
  API_PATH_SESSION_HISTORY,
  API_PATH_STUDENTS,
  API_PATH_UPCOMING_SESSIONS,
  ICON_SIZE_SMALL,
  LABEL_DOC_LINK,
  MESSAGE_UNKNOWN_ERROR,
  ROUTE_HOME,
  STUDENT_TAB_HISTORY,
  STUDENT_TAB_PAYMENTS,
  STUDENT_TAB_UPCOMING,
} from './constants';
import {
  HistoryTab,
  PaymentsResponse,
  PaymentsTab,
  SessionHistoryResponse,
  UpcomingSessionsResponse,
  UpcomingTab,
} from './StudentTabs';
import { useAuthorizedData } from './useAuthorizedData';

const STUDENT_TABS = [STUDENT_TAB_UPCOMING, STUDENT_TAB_HISTORY, STUDENT_TAB_PAYMENTS];

function studentApiPath(studentName: string, path: string): string {
  return `${API_PATH_STUDENTS}/${encodeURIComponent(studentName)}/${path}`;
}

function HistoryPanel({ studentName, onLoggedOut }: { studentName: string; onLoggedOut: () => void }) {
  const { data, loadFailed } = useAuthorizedData<SessionHistoryResponse>(studentApiPath(studentName, API_PATH_SESSION_HISTORY), onLoggedOut);
  return <HistoryTab data={data} loadFailed={loadFailed} />;
}

function PaymentsPanel({ studentName, onLoggedOut }: { studentName: string; onLoggedOut: () => void }) {
  const { data, loadFailed } = useAuthorizedData<PaymentsResponse>(studentApiPath(studentName, API_PATH_PAYMENTS), onLoggedOut);
  return <PaymentsTab data={data} loadFailed={loadFailed} />;
}

export default function StudentPage({ onLoggedOut, onPhoneNumberLoaded }: { onLoggedOut: () => void; onPhoneNumberLoaded: (phoneNumber: string) => void }) {
  const { studentName = '', tab = STUDENT_TAB_UPCOMING } = useParams();
  const navigate = useNavigate();
  const upcoming = useAuthorizedData<UpcomingSessionsResponse>(studentApiPath(studentName, API_PATH_UPCOMING_SESSIONS), onLoggedOut);
  const loadedPhoneNumber = upcoming.data?.phoneNumber;

  useEffect(() => {
    if (loadedPhoneNumber) {
      onPhoneNumberLoaded(loadedPhoneNumber);
    }
  }, [loadedPhoneNumber, onPhoneNumberLoaded]);

  if (!STUDENT_TABS.includes(tab)) {
    return <Navigate to={`/students/${encodeURIComponent(studentName)}/${STUDENT_TAB_UPCOMING}`} replace />;
  }

  const homeLink = (
    <Anchor component={Link} to={ROUTE_HOME} size="sm">
      <IconArrowLeft size={ICON_SIZE_SMALL} /> Home
    </Anchor>
  );

  if (!upcoming.data) {
    let status;
    if (upcoming.notFound) {
      status = <Text>Student not found</Text>;
    } else if (upcoming.loadFailed) {
      status = (
        <Alert color="red" variant="light">
          {MESSAGE_UNKNOWN_ERROR}
        </Alert>
      );
    } else {
      status = (
        <Center>
          <Loader />
        </Center>
      );
    }
    return (
      <Card>
        <Stack gap="sm">
          {homeLink}
          {status}
        </Stack>
      </Card>
    );
  }

  return (
    <Card>
      <Stack gap="sm">
        {homeLink}
        <Title order={2}>{studentName}</Title>
        {upcoming.data.docUrl && (
          <Anchor href={upcoming.data.docUrl} target="_blank" rel="noopener noreferrer" size="sm">
            <IconFileText size={ICON_SIZE_SMALL} /> {LABEL_DOC_LINK}
          </Anchor>
        )}
        <Tabs value={tab} onChange={(value) => value && navigate(`/students/${encodeURIComponent(studentName)}/${value}`)}>
          <Tabs.List>
            <Tabs.Tab value={STUDENT_TAB_UPCOMING}>Upcoming</Tabs.Tab>
            <Tabs.Tab value={STUDENT_TAB_HISTORY}>History</Tabs.Tab>
            <Tabs.Tab value={STUDENT_TAB_PAYMENTS}>Payments</Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value={STUDENT_TAB_UPCOMING} pt="md">
            {tab === STUDENT_TAB_UPCOMING && <UpcomingTab studentName={studentName} data={upcoming.data} loadFailed={upcoming.loadFailed} onLoggedOut={onLoggedOut} />}
          </Tabs.Panel>
          <Tabs.Panel value={STUDENT_TAB_HISTORY} pt="md">
            {tab === STUDENT_TAB_HISTORY && <HistoryPanel studentName={studentName} onLoggedOut={onLoggedOut} />}
          </Tabs.Panel>
          <Tabs.Panel value={STUDENT_TAB_PAYMENTS} pt="md">
            {tab === STUDENT_TAB_PAYMENTS && <PaymentsPanel studentName={studentName} onLoggedOut={onLoggedOut} />}
          </Tabs.Panel>
        </Tabs>
      </Stack>
    </Card>
  );
}
