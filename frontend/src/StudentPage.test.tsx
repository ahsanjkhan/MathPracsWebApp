import { screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AuthState } from './auth';
import { AUTH_STORAGE_KEY, ROUTE_STUDENT_TAB } from './constants';
import StudentPage from './StudentPage';
import { renderWithMantine } from './test/render';

const auth: AuthState = {
  phoneNumber: '+18324174712',
  idToken: 'id-token',
  accessToken: 'access-token',
  refreshToken: 'refresh-token',
  expiresAt: Date.now() + 60 * 60 * 1000,
};

function renderStudentPage(path: string) {
  localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth));
  return renderWithMantine(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={ROUTE_STUDENT_TAB} element={<StudentPage apiUrl="https://api.example.com/prod/" onLoggedOut={vi.fn()} />} />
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
});
