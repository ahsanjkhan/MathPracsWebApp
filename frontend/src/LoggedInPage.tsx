import { useState } from 'react';
import { Button, Card, Stack, Text, Title } from '@mantine/core';
import { parsePhoneNumberFromString } from 'libphonenumber-js';
import { AuthState, logout } from './auth';

export default function LoggedInPage({ apiUrl, auth, onLoggedOut }: { apiUrl: string; auth: AuthState; onLoggedOut: () => void }) {
  const [loggingOut, setLoggingOut] = useState(false);
  const displayPhoneNumber = parsePhoneNumberFromString(auth.phoneNumber)?.formatInternational() ?? auth.phoneNumber;

  async function logOut() {
    setLoggingOut(true);
    await logout(apiUrl, auth);
    onLoggedOut();
  }

  return (
    <Card>
      <Stack>
        <Title order={2}>MathPracs</Title>
        <Text>Logged in as {displayPhoneNumber}</Text>
        <Button variant="outline" loading={loggingOut} onClick={logOut}>
          Log out
        </Button>
      </Stack>
    </Card>
  );
}
