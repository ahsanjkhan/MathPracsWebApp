import { useRef, useState } from 'react';
import { Alert, Button, Card, Center, Group, Image, PinInput, Stack, Text, Title } from '@mantine/core';
import { Turnstile, TurnstileInstance } from '@marsidev/react-turnstile';
import { postJson } from './api';
import { API_PATH_LOGIN_CODE, API_PATH_LOGIN_VERIFY, DEFAULT_COUNTRY, LOGIN_CODE_LENGTH, LOGIN_LOGO_WIDTH, LOGO_ALT_TEXT, LOGO_DETAILED_PATH, MESSAGE_UNKNOWN_ERROR, TURNSTILE_APPEARANCE } from './constants';
import PhoneNumberInput, { PhoneNumberValue, toE164 } from './PhoneNumberInput';

interface Notice {
  type: 'info' | 'error';
  text: string;
}

export default function LoginPage({ turnstileSiteKey, onLoggedIn }: { turnstileSiteKey: string; onLoggedIn: (phoneNumber: string) => void }) {
  const [phone, setPhone] = useState<PhoneNumberValue>({ country: DEFAULT_COUNTRY, nationalNumber: '' });
  const [codeSent, setCodeSent] = useState(false);
  const [code, setCode] = useState('');
  const [notice, setNotice] = useState<Notice | null>(null);
  const [sendingCode, setSendingCode] = useState(false);
  const [loggingIn, setLoggingIn] = useState(false);
  const [turnstileToken, setTurnstileToken] = useState('');
  const turnstileRef = useRef<TurnstileInstance>(null);

  const phoneNumber = toE164(phone);

  function changePhone(value: PhoneNumberValue) {
    setPhone(value);
    setCodeSent(false);
    setCode('');
    setNotice(null);
  }

  async function sendCode() {
    if (!phoneNumber || !turnstileToken) {
      return;
    }
    setSendingCode(true);
    try {
      const { status, data } = await postJson(API_PATH_LOGIN_CODE, { phoneNumber, turnstileToken });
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
      setTurnstileToken('');
      turnstileRef.current?.reset();
      setSendingCode(false);
    }
  }

  async function logIn() {
    if (!phoneNumber) {
      return;
    }
    setLoggingIn(true);
    try {
      const { status, data } = await postJson(API_PATH_LOGIN_VERIFY, { phoneNumber, code });
      if (status === 200) {
        onLoggedIn(phoneNumber);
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
        <Center>
          <Image src={LOGO_DETAILED_PATH} alt={LOGO_ALT_TEXT} w={LOGIN_LOGO_WIDTH} fit="contain" />
        </Center>
        <Title order={2}>Log in to MathPracs</Title>
        <PhoneNumberInput value={phone} onChange={changePhone} disabled={sendingCode || loggingIn} />
        <Center>
          <Turnstile
            ref={turnstileRef}
            siteKey={turnstileSiteKey}
            options={{ appearance: TURNSTILE_APPEARANCE }}
            onSuccess={setTurnstileToken}
            onExpire={() => setTurnstileToken('')}
            onError={() => setTurnstileToken('')}
          />
        </Center>
        {!codeSent && (
          <Button disabled={!phoneNumber || !turnstileToken} loading={sendingCode} onClick={sendCode}>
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
              <Button variant="subtle" color="gold" loading={sendingCode} disabled={loggingIn || !turnstileToken} onClick={sendCode}>
                Send a new code
              </Button>
            </Group>
          </Stack>
        )}
      </Stack>
    </Card>
  );
}
