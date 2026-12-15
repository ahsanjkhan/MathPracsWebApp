import { Badge, Box, Divider, Group, Stack, Text } from '@mantine/core';
import { IconCircleCheck } from '@tabler/icons-react';
import { ICON_SIZE_SMALL } from './constants';
import { formatSessionDate, formatSessionTime } from './format';

export interface SessionRowProps {
  utcStart: string;
  utcEnd: string;
  timeZone: string;
  isDemo: boolean;
  isNoShow?: boolean;
  isCompleted?: boolean;
  tutorName: string | null;
}

export default function SessionRow({ utcStart, utcEnd, timeZone, isDemo, isNoShow = false, isCompleted = false, tutorName }: SessionRowProps) {
  return (
    <Box>
      <Divider />
      <Stack gap={4} py="xs">
        <Text fw={600}>{formatSessionDate(utcStart, timeZone)}</Text>
        <Text>{formatSessionTime(utcStart, utcEnd, timeZone)}</Text>
        {(isCompleted || isDemo || isNoShow || tutorName) && (
          <Group gap="xs">
            {isCompleted && (
              <Badge color="green" variant="light" size="sm" leftSection={<IconCircleCheck size={ICON_SIZE_SMALL} />}>
                Completed
              </Badge>
            )}
            {isNoShow && (
              <Badge color="red" variant="light" size="sm">
                No-show
              </Badge>
            )}
            {isDemo && (
              <Badge color="gold" variant="light" size="sm">
                Demo
              </Badge>
            )}
            {tutorName && (
              <Badge color="navy" variant="light" size="sm">
                With {tutorName}
              </Badge>
            )}
          </Group>
        )}
      </Stack>
    </Box>
  );
}
