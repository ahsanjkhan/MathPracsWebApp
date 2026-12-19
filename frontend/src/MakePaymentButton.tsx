import { Button } from '@mantine/core';
import { IconCash } from '@tabler/icons-react';
import { ICON_SIZE_SMALL, LABEL_MAKE_PAYMENT } from './constants';

export default function MakePaymentButton({ paymentDocUrl }: { paymentDocUrl: string }) {
  return (
    <Button
      component="a"
      href={paymentDocUrl}
      target="_blank"
      rel="noopener noreferrer"
      variant="default"
      fullWidth
      leftSection={<IconCash size={ICON_SIZE_SMALL} />}
    >
      {LABEL_MAKE_PAYMENT}
    </Button>
  );
}
