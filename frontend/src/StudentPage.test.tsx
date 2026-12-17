import { screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ROUTE_STUDENT_TAB } from './constants';
import StudentPage from './StudentPage';
import { renderWithMantine } from './test/render';

function renderStudentPage(path: string, onPhoneNumberLoaded = vi.fn()) {
  return renderWithMantine(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={ROUTE_STUDENT_TAB} element={<StudentPage onLoggedOut={vi.fn()} onPhoneNumberLoaded={onPhoneNumberLoaded} />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('StudentPage', () => {
  it('shows the student name only after the API confirms the student', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ timezone: 'America/Chicago', sessions: [] }), { status: 200 }));

    renderStudentPage('/students/Isaac%20SAT/upcoming');

    expect(await screen.findByRole('heading', { name: 'Isaac SAT' })).toBeInTheDocument();
  });

  it('never echoes the URL name when the student is not found', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ message: 'Student not found.' }), { status: 404 }));

    renderStudentPage('/students/Your%20balance%20is%20overdue/upcoming');

    expect(await screen.findByText('Student not found')).toBeInTheDocument();
    expect(screen.queryByText('Your balance is overdue')).not.toBeInTheDocument();
  });

  it('passes up the logged-in number from the API so the menu can show it', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ phoneNumber: '+12025550123', timezone: 'America/Chicago', docUrl: null, sessions: [] }), { status: 200 }));
    const onPhoneNumberLoaded = vi.fn();

    renderStudentPage('/students/Isaac%20SAT/upcoming', onPhoneNumberLoaded);

    await waitFor(() => expect(onPhoneNumberLoaded).toHaveBeenCalledWith('+12025550123'));
  });
});
