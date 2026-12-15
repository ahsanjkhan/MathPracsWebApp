import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import MonthControl from './MonthControl';
import { renderWithMantine } from './test/render';

const months = ['2026-12', '2026-11', '2026-10'];

describe('MonthControl', () => {
  it('shows the selected month and disables Next on the newest month', () => {
    renderWithMantine(<MonthControl months={months} value="2026-12" onChange={vi.fn()} />);

    expect(screen.getByDisplayValue('December 2026')).toBeInTheDocument();
    expect(screen.getByLabelText('Next month')).toBeDisabled();
    expect(screen.getByLabelText('Previous month')).toBeEnabled();
  });

  it('steps to the previous month', () => {
    const onChange = vi.fn();
    renderWithMantine(<MonthControl months={months} value="2026-12" onChange={onChange} />);

    fireEvent.click(screen.getByLabelText('Previous month'));

    expect(onChange).toHaveBeenCalledWith('2026-11');
  });

  it('disables Previous on the oldest month', () => {
    renderWithMantine(<MonthControl months={months} value="2026-10" onChange={vi.fn()} />);

    expect(screen.getByLabelText('Previous month')).toBeDisabled();
  });
});
