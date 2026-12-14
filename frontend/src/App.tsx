import { useEffect, useState } from 'react';
import { Alert, Center, Container, Loader, Space } from '@mantine/core';
import { AuthState, restoreAuth } from './auth';
import { AppConfig, loadConfig } from './config';
import { MESSAGE_UNKNOWN_ERROR } from './constants';
import LoggedInPage from './LoggedInPage';
import LoginPage from './LoginPage';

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

  let content;
  if (loading) {
    content = (
      <Center>
        <Loader />
      </Center>
    );
  } else if (loadFailed || !config) {
    content = <Alert color="red" variant="light">{MESSAGE_UNKNOWN_ERROR}</Alert>;
  } else if (auth) {
    content = <LoggedInPage apiUrl={config.apiUrl} auth={auth} onLoggedOut={() => setAuth(null)} />;
  } else {
    content = <LoginPage apiUrl={config.apiUrl} turnstileSiteKey={config.turnstileSiteKey} onLoggedIn={setAuth} />;
  }

  return (
    <Container size="xs">
      <Space h="xl" />
      {content}
    </Container>
  );
}
