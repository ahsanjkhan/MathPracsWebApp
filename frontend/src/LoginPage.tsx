import { useState } from 'react';
import { Alert, Button, Card, Group, PinInput, Stack, Text, Title } from '@mantine/core';
import { postJson } from './api';
import { AuthState, expiresAtFromNow, saveAuth } from './auth';
import { API_PATH_LOGIN_CODE, API_PATH_LOGIN_VERIFY, DEFAULT_COUNTRY, LOGIN_CODE_LENGTH, MESSAGE_UNKNOWN_ERROR } from './constants';
import PhoneNumberInput, { PhoneNumberValue, toE164 } from './PhoneNumberInput';

interface Notice {
  type: 'info' | 'error';
  text: string;
}

export default function LoginPage({ apiUrl, onLoggedIn }: { apiUrl: string; onLoggedIn: (auth: AuthState) => void }) {
  const [phone, setPhone] = useState<PhoneNumberValue>({ country: DEFAULT_COUNTRY, nationalNumber: '' });
  const [codeSent, setCodeSent] = useState(false);
  const [code, setCode] = useState('');
  const [notice, setNotice] = useState<Notice | null>(null);
  const [sendingCode, setSendingCode] = useState(false);
  const [loggingIn, setLoggingIn] = useState(false);

  const phoneNumber = toE164(phone);

  function changePhone(value: PhoneNumberValue) {
    setPhone(value);
    setCodeSent(false);
    setCode('');
    setNotice(null);
  }

  async function sendCode() {
    if (!phoneNumber) {
      return;
    }
    setSendingCode(true);
    try {
      const { status, data } = await postJson(apiUrl, API_PATH_LOGIN_CODE, { phoneNumber });
      if (status === 200) {
        setCodeSent(true);
        setCode('');
        setNotice({ type: 'info', text: data.message });
      } else {
        setNotice({ type: 'error', text: data.message ?? MESSAGE_UNKNOWN_ERROR });
      }
    } catch {
      setNotice({ type: 'error', text: MESSAGE_UNKNOWN_ERROR });
    } finally {
      setSendingCode(false);
    }
  }

  async function logIn() {
    if (!phoneNumber) {
      return;
    }
    setLoggingIn(true);
    try {
      const { status, data } = await postJson(apiUrl, API_PATH_LOGIN_VERIFY, { phoneNumber, code });
      if (status === 200) {
        const auth: AuthState = {
          phoneNumber,
          idToken: data.idToken,
          accessToken: data.accessToken,
          refreshToken: data.refreshToken,
          expiresAt: expiresAtFromNow(data.expiresIn),
        };
        saveAuth(auth);
        onLoggedIn(auth);
      } else {
        setNotice({ type: 'error', text: data.message ?? MESSAGE_UNKNOWN_ERROR });
      }
    } catch {
      setNotice({ type: 'error', text: MESSAGE_UNKNOWN_ERROR });
    } finally {
      setLoggingIn(false);
    }
  }

  return (
    <Card>
      <Stack>
        <Title order={2}>Log in to MathPracs</Title>
        <PhoneNumberInput value={phone} onChange={changePhone} disabled={sendingCode || loggingIn} />
        {!codeSent && (
          <Button disabled={!phoneNumber} loading={sendingCode} onClick={sendCode}>
            Send code
          </Button>
        )}
        {notice && (
          <Alert color={notice.type === 'error' ? 'red' : 'navy'} variant="light">
            <Text size="sm">{notice.text}</Text>
          </Alert>
        )}
        {codeSent && (
          <Stack>
            <PinInput
              length={LOGIN_CODE_LENGTH}
              type="number"
              oneTimeCode
              value={code}
              onChange={setCode}
              disabled={loggingIn}
            />
            <Group>
              <Button disabled={code.length !== LOGIN_CODE_LENGTH} loading={loggingIn} onClick={logIn}>
                Log in
              </Button>
              <Button variant="subtle" color="gold" loading={sendingCode} disabled={loggingIn} onClick={sendCode}>
                Send a new code
              </Button>
            </Group>
          </Stack>
        )}
      </Stack>
    </Card>
  );
}
