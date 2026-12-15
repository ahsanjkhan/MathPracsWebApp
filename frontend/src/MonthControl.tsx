import { ActionIcon, Group, Select } from '@mantine/core';
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react';
import { ICON_SIZE } from './constants';
import { formatMonthKey } from './format';

export default function MonthControl({ months, value, onChange }: { months: string[]; value: string; onChange: (month: string) => void }) {
  const index = months.indexOf(value);
  const olderMonth = index >= 0 && index < months.length - 1 ? months[index + 1] : null;
  const newerMonth = index > 0 ? months[index - 1] : null;

  return (
    <Group gap="xs" wrap="nowrap">
      <ActionIcon variant="default" size="lg" aria-label="Previous month" disabled={!olderMonth} onClick={() => olderMonth && onChange(olderMonth)}>
        <IconChevronLeft size={ICON_SIZE} />
      </ActionIcon>
      <Select
        flex={1}
        aria-label="Month"
        data={months.map((month) => ({ value: month, label: formatMonthKey(month) }))}
        value={value}
        onChange={(month) => month && onChange(month)}
        allowDeselect={false}
        withCheckIcon={false}
      />
      <ActionIcon variant="default" size="lg" aria-label="Next month" disabled={!newerMonth} onClick={() => newerMonth && onChange(newerMonth)}>
        <IconChevronRight size={ICON_SIZE} />
      </ActionIcon>
    </Group>
  );
}
