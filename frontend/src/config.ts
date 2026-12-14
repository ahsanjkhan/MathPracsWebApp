import { CONFIG_FILE_PATH } from './constants';

export interface AppConfig {
  apiUrl: string;
  turnstileSiteKey: string;
}

export async function loadConfig(): Promise<AppConfig> {
  const response = await fetch(CONFIG_FILE_PATH);
  if (!response.ok) {
    throw new Error(`Failed to load ${CONFIG_FILE_PATH}: ${response.status}`);
  }
  return (await response.json()) as AppConfig;
}
