import { useCallback, useEffect, useState } from 'react';
import { Alert, Center, Container, Loader, Space } from '@mantine/core';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AuthState, restoreAuth } from './auth';
import { AppConfig, loadConfig } from './config';
import { MESSAGE_UNKNOWN_ERROR, ROUTE_HOME, ROUTE_LOGIN, ROUTE_STUDENT, ROUTE_STUDENT_TAB } from './constants';
import HomePage from './HomePage';
import LoginPage from './LoginPage';
import StudentPage from './StudentPage';

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    loadConfig()
      .then(async (loadedConfig) => {
        setConfig(loadedConfig);
        setAuth(await restoreAuth(loadedConfig.apiUrl));
      })
      .catch(() => setLoadFailed(true))
      .finally(() => setLoading(false));
  }, []);

  const handleLoggedOut = useCallback(() => setAuth(null), []);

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
          element={auth ? <HomePage apiUrl={config.apiUrl} auth={auth} onLoggedOut={handleLoggedOut} /> : <Navigate to={ROUTE_LOGIN} replace />}
        />
        <Route
          path={ROUTE_LOGIN}
          element={auth ? <Navigate to={ROUTE_HOME} replace /> : <LoginPage apiUrl={config.apiUrl} turnstileSiteKey={config.turnstileSiteKey} onLoggedIn={setAuth} />}
        />
        <Route
          path={ROUTE_STUDENT_TAB}
          element={auth ? <StudentPage apiUrl={config.apiUrl} onLoggedOut={handleLoggedOut} /> : <Navigate to={ROUTE_LOGIN} replace />}
        />
        <Route
          path={ROUTE_STUDENT}
          element={auth ? <StudentPage apiUrl={config.apiUrl} onLoggedOut={handleLoggedOut} /> : <Navigate to={ROUTE_LOGIN} replace />}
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
