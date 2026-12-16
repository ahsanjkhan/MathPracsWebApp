import { useEffect, useState } from 'react';
import { getJson } from './api';
import { HTTP_STATUS_NOT_FOUND, HTTP_STATUS_UNAUTHORIZED } from './constants';

export interface AuthorizedData<T> {
  data: T | null;
  loadFailed: boolean;
  notFound: boolean;
}

export function useAuthorizedData<T>(path: string, onLoggedOut: () => void): AuthorizedData<T> {
  const [data, setData] = useState<T | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setLoadFailed(false);
    setNotFound(false);

    async function load() {
      const { status, data: body } = await getJson(path);
      if (cancelled) {
        return;
      }
      if (status === HTTP_STATUS_UNAUTHORIZED) {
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
  }, [path, onLoggedOut]);

  return { data, loadFailed, notFound };
}
