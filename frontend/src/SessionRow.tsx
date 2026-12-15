import { Badge, Box, Divider, Group, Stack, Text } from '@mantine/core';
import { IconCircleCheck } from '@tabler/icons-react';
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
          <Group gap={6} wrap="nowrap">
            {isCompleted && <IconCircleCheck size={18} color="var(--mantine-color-green-7)" aria-label="Completed" />}
            <Text>{formatSessionDate(utcStart, timeZone)}</Text>
          </Group>
          <Text c="dimmed" ta="right">
            {formatSessionTime(utcStart, utcEnd, timeZone)}
          </Text>
        </Group>
        {(isDemo || isNoShow || tutorName) && (
          <Group gap="xs">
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
