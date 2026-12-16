import { API_BASE_PATH, API_PATH_LOGIN_REFRESH, HTTP_STATUS_UNAUTHORIZED } from './constants';

export interface ApiResponse {
  status: number;
  data: Record<string, any>;
}

export async function getJson(path: string): Promise<ApiResponse> {
  let response = await fetch(`${API_BASE_PATH}${path}`);
  if (response.status === HTTP_STATUS_UNAUTHORIZED && (await refreshLogin())) {
    response = await fetch(`${API_BASE_PATH}${path}`);
  }
  return toApiResponse(response);
}

export async function postJson(path: string, body: object): Promise<ApiResponse> {
  const response = await fetch(`${API_BASE_PATH}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return toApiResponse(response);
}

async function refreshLogin(): Promise<boolean> {
  const response = await fetch(`${API_BASE_PATH}${API_PATH_LOGIN_REFRESH}`, { method: 'POST' });
  return response.ok;
}

async function toApiResponse(response: Response): Promise<ApiResponse> {
  return { status: response.status, data: await response.json().catch(() => ({})) };
}
