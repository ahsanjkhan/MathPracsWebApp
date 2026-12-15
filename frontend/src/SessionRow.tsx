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
        <Group justify="space-between" wrap="nowrap">
          <Text>{formatSessionDate(utcStart, timeZone)}</Text>
          <Text c="dimmed" ta="right">
            {formatSessionTime(utcStart, utcEnd, timeZone)}
          </Text>
        </Group>
        {(isCompleted || isDemo || isNoShow || tutorName) && (
          <Group gap="xs">
            {isCompleted && (
              <Badge color="green" variant="light" leftSection={<IconCircleCheck size={ICON_SIZE_SMALL} />}>
                Completed
              </Badge>
            )}
            {isNoShow && (
              <Badge color="red" variant="light">
                No-show
              </Badge>
            )}
            {isDemo && (
              <Badge color="gold" variant="light">
                Demo
              </Badge>
            )}
            {tutorName && (
              <Badge color="navy" variant="light">
                With {tutorName}
              </Badge>
            )}
          </Group>
        )}
      </Stack>
    </Box>
  );
}
