import { fireEvent, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import Navbar from './Navbar';
import { renderWithMantine } from './test/render';

describe('Navbar', () => {
  it('shows only the logo before login', () => {
    renderWithMantine(<MemoryRouter><Navbar loggedIn={false} phoneNumber="" onLogOut={vi.fn()} /></MemoryRouter>);

    expect(screen.getByAltText('MathPracs Tutoring')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Account menu' })).not.toBeInTheDocument();
  });

  it('keeps Log out inside the account menu', async () => {
    const onLogOut = vi.fn();
    renderWithMantine(<MemoryRouter><Navbar loggedIn phoneNumber="+15555550123" onLogOut={onLogOut} /></MemoryRouter>);

    expect(screen.queryByText('Log out')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }));
    expect(await screen.findByText('Logged in as +1 555 555 0123')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Log out'));
    expect(onLogOut).toHaveBeenCalled();
  });
});
