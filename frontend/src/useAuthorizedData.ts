import { useEffect, useState } from 'react';
import { getJson } from './api';
import { clearAuth, restoreAuth } from './auth';
import { HTTP_STATUS_NOT_FOUND, HTTP_STATUS_UNAUTHORIZED } from './constants';

export interface AuthorizedData<T> {
  data: T | null;
  loadFailed: boolean;
  notFound: boolean;
}

export function useAuthorizedData<T>(apiUrl: string, path: string, onLoggedOut: () => void): AuthorizedData<T> {
  const [data, setData] = useState<T | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setLoadFailed(false);
    setNotFound(false);

    async function load() {
      const currentAuth = await restoreAuth(apiUrl);
      if (!currentAuth) {
        onLoggedOut();
        return;
      }
      const { status, data: body } = await getJson(apiUrl, path, currentAuth.idToken);
      if (cancelled) {
        return;
      }
      if (status === HTTP_STATUS_UNAUTHORIZED) {
        clearAuth();
        onLoggedOut();
        return;
      }
      if (status === HTTP_STATUS_NOT_FOUND) {
        setNotFound(true);
        return;
      }
      if (status !== 200) {
        setLoadFailed(true);
        return;
      }
      setData(body as T);
    }

    load().catch(() => {
      if (!cancelled) {
        setLoadFailed(true);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [apiUrl, path, onLoggedOut]);

  return { data, loadFailed, notFound };
}
