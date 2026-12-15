export interface ApiResponse {
  status: number;
  data: Record<string, any>;
}

export async function getJson(apiUrl: string, path: string, idToken: string): Promise<ApiResponse> {
  const response = await fetch(new URL(path, apiUrl), {
    method: 'GET',
    headers: { Authorization: idToken },
  });
  return { status: response.status, data: await response.json().catch(() => ({})) };
}

export async function postJson(apiUrl: string, path: string, body: object): Promise<ApiResponse> {
  const response = await fetch(new URL(path, apiUrl), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return { status: response.status, data: await response.json().catch(() => ({})) };
}
