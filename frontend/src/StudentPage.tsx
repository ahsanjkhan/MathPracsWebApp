import { Anchor, Card, Stack, Tabs, Title } from '@mantine/core';
import { IconArrowLeft } from '@tabler/icons-react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  API_PATH_PAYMENTS,
  API_PATH_SESSION_HISTORY,
  API_PATH_STUDENTS,
  API_PATH_UPCOMING_SESSIONS,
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

function UpcomingPanel({ apiUrl, studentName, onLoggedOut }: { apiUrl: string; studentName: string; onLoggedOut: () => void }) {
  const { data, loadFailed } = useAuthorizedData<UpcomingSessionsResponse>(apiUrl, studentApiPath(studentName, API_PATH_UPCOMING_SESSIONS), onLoggedOut);
  return <UpcomingTab data={data} loadFailed={loadFailed} />;
}

function HistoryPanel({ apiUrl, studentName, onLoggedOut }: { apiUrl: string; studentName: string; onLoggedOut: () => void }) {
  const { data, loadFailed } = useAuthorizedData<SessionHistoryResponse>(apiUrl, studentApiPath(studentName, API_PATH_SESSION_HISTORY), onLoggedOut);
  return <HistoryTab data={data} loadFailed={loadFailed} />;
}

function PaymentsPanel({ apiUrl, studentName, onLoggedOut }: { apiUrl: string; studentName: string; onLoggedOut: () => void }) {
  const { data, loadFailed } = useAuthorizedData<PaymentsResponse>(apiUrl, studentApiPath(studentName, API_PATH_PAYMENTS), onLoggedOut);
  return <PaymentsTab data={data} loadFailed={loadFailed} />;
}

export default function StudentPage({ apiUrl, onLoggedOut }: { apiUrl: string; onLoggedOut: () => void }) {
  const { studentName = '', tab = STUDENT_TAB_UPCOMING } = useParams();
  const navigate = useNavigate();

  if (!STUDENT_TABS.includes(tab)) {
    return <Navigate to={`/students/${encodeURIComponent(studentName)}/${STUDENT_TAB_UPCOMING}`} replace />;
  }

  return (
    <Card>
      <Stack gap="sm">
        <Anchor component={Link} to={ROUTE_HOME} size="sm">
          <IconArrowLeft size={14} /> Home
        </Anchor>
        <Title order={2}>{studentName}</Title>
        <Tabs value={tab} onChange={(value) => value && navigate(`/students/${encodeURIComponent(studentName)}/${value}`)}>
          <Tabs.List>
            <Tabs.Tab value={STUDENT_TAB_UPCOMING}>Upcoming</Tabs.Tab>
            <Tabs.Tab value={STUDENT_TAB_HISTORY}>History</Tabs.Tab>
            <Tabs.Tab value={STUDENT_TAB_PAYMENTS}>Payments</Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value={STUDENT_TAB_UPCOMING} pt="md">
            {tab === STUDENT_TAB_UPCOMING && <UpcomingPanel apiUrl={apiUrl} studentName={studentName} onLoggedOut={onLoggedOut} />}
          </Tabs.Panel>
          <Tabs.Panel value={STUDENT_TAB_HISTORY} pt="md">
            {tab === STUDENT_TAB_HISTORY && <HistoryPanel apiUrl={apiUrl} studentName={studentName} onLoggedOut={onLoggedOut} />}
          </Tabs.Panel>
          <Tabs.Panel value={STUDENT_TAB_PAYMENTS} pt="md">
            {tab === STUDENT_TAB_PAYMENTS && <PaymentsPanel apiUrl={apiUrl} studentName={studentName} onLoggedOut={onLoggedOut} />}
          </Tabs.Panel>
        </Tabs>
      </Stack>
    </Card>
  );
}
