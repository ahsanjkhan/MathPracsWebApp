import { useCallback, useEffect, useState } from 'react';
import { Alert, AppShell, Center, Container, Loader } from '@mantine/core';
import { Navigate, Route, Routes } from 'react-router-dom';
import { clearLoggedIn, getLoggedInPhoneNumber, isLoggedIn, logout, markLoggedIn } from './auth';
import { AppConfig, loadConfig } from './config';
import { MESSAGE_UNKNOWN_ERROR, NAVBAR_HEIGHT, ROUTE_HOME, ROUTE_LOGIN, ROUTE_STUDENT, ROUTE_STUDENT_TAB } from './constants';
import HomePage from './HomePage';
import LoginPage from './LoginPage';
import Navbar from './Navbar';
import StudentPage from './StudentPage';

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [loggedIn, setLoggedIn] = useState(isLoggedIn);
  const [phoneNumber, setPhoneNumber] = useState(getLoggedInPhoneNumber);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    loadConfig()
      .then(setConfig)
      .catch(() => setLoadFailed(true))
      .finally(() => setLoading(false));
  }, []);

  const handleLoggedOut = useCallback(() => {
    clearLoggedIn();
    setLoggedIn(false);
  }, []);

  const handleLoggedIn = useCallback((loggedInPhoneNumber: string) => {
    markLoggedIn(loggedInPhoneNumber);
    setPhoneNumber(loggedInPhoneNumber);
    setLoggedIn(true);
  }, []);

  const handlePhoneNumberLoaded = useCallback((loadedPhoneNumber: string) => {
    markLoggedIn(loadedPhoneNumber);
    setPhoneNumber(loadedPhoneNumber);
  }, []);

  const handleLogOut = useCallback(async () => {
    await logout();
    setLoggedIn(false);
  }, []);

  let content;
  if (loading) {
    content = (
      <Center>
        <Loader />
      </Center>
    );
  } else if (loadFailed || !config) {
    content = <Alert color="red" variant="light">{MESSAGE_UNKNOWN_ERROR}</Alert>;
  } else {
    content = (
      <Routes>
        <Route
          path={ROUTE_HOME}
          element={loggedIn ? <HomePage onLoggedOut={handleLoggedOut} onPhoneNumberLoaded={handlePhoneNumberLoaded} /> : <Navigate to={ROUTE_LOGIN} replace />}
        />
        <Route
          path={ROUTE_LOGIN}
          element={loggedIn ? <Navigate to={ROUTE_HOME} replace /> : <LoginPage turnstileSiteKey={config.turnstileSiteKey} onLoggedIn={handleLoggedIn} />}
        />
        <Route
          path={ROUTE_STUDENT_TAB}
          element={loggedIn ? <StudentPage onLoggedOut={handleLoggedOut} /> : <Navigate to={ROUTE_LOGIN} replace />}
        />
        <Route
          path={ROUTE_STUDENT}
          element={loggedIn ? <StudentPage onLoggedOut={handleLoggedOut} /> : <Navigate to={ROUTE_LOGIN} replace />}
        />
        <Route path="*" element={<Navigate to={ROUTE_HOME} replace />} />
      </Routes>
    );
  }

  return (
    <AppShell header={{ height: NAVBAR_HEIGHT }} padding="md">
      <AppShell.Header bg="white">
        <Navbar loggedIn={loggedIn} phoneNumber={phoneNumber} onLogOut={handleLogOut} />
      </AppShell.Header>
      <AppShell.Main>
        <Container size="xs" px={0}>
          {content}
        </Container>
      </AppShell.Main>
    </AppShell>
  );
}
