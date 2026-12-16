import { useCallback, useEffect, useState } from 'react';
import { Alert, Center, Container, Loader, Space } from '@mantine/core';
import { Navigate, Route, Routes } from 'react-router-dom';
import { clearLoggedIn, isLoggedIn, markLoggedIn } from './auth';
import { AppConfig, loadConfig } from './config';
import { MESSAGE_UNKNOWN_ERROR, ROUTE_HOME, ROUTE_LOGIN, ROUTE_STUDENT, ROUTE_STUDENT_TAB } from './constants';
import HomePage from './HomePage';
import LoginPage from './LoginPage';
import StudentPage from './StudentPage';

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [loggedIn, setLoggedIn] = useState(isLoggedIn);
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

  const handleLoggedIn = useCallback(() => {
    markLoggedIn();
    setLoggedIn(true);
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
          element={loggedIn ? <HomePage onLoggedOut={handleLoggedOut} /> : <Navigate to={ROUTE_LOGIN} replace />}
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
    <Container size="xs">
      <Space h="xl" />
      {content}
    </Container>
  );
}
