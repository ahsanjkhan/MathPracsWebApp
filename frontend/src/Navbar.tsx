import { ActionIcon, Group, Image, Menu } from '@mantine/core';
import { IconLogout, IconMenu2 } from '@tabler/icons-react';
import { parsePhoneNumberFromString } from 'libphonenumber-js';
import { Link } from 'react-router-dom';
import { ICON_SIZE, LOGO_ALT_TEXT, LOGO_SIMPLE_PATH, NAVBAR_LOGO_HEIGHT, ROUTE_HOME } from './constants';

export default function Navbar({ loggedIn, phoneNumber, onLogOut }: { loggedIn: boolean; phoneNumber: string; onLogOut: () => void }) {
  const displayPhoneNumber = parsePhoneNumberFromString(phoneNumber)?.formatInternational() ?? phoneNumber;

  return (
    <Group h="100%" px="md" justify="space-between" wrap="nowrap">
      <Link to={ROUTE_HOME}>
        <Image src={LOGO_SIMPLE_PATH} alt={LOGO_ALT_TEXT} h={NAVBAR_LOGO_HEIGHT} w="auto" fit="contain" />
      </Link>
      {loggedIn && (
        <Menu position="bottom-end">
          <Menu.Target>
            <ActionIcon variant="subtle" size="lg" aria-label="Account menu">
              <IconMenu2 size={ICON_SIZE} />
            </ActionIcon>
          </Menu.Target>
          <Menu.Dropdown>
            {displayPhoneNumber && <Menu.Label>Logged in as {displayPhoneNumber}</Menu.Label>}
            <Menu.Item leftSection={<IconLogout size={ICON_SIZE} />} onClick={onLogOut}>
              Log out
            </Menu.Item>
          </Menu.Dropdown>
        </Menu>
      )}
    </Group>
  );
}
