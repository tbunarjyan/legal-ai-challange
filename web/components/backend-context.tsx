"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { api } from "@/lib/api";
import type { Settings } from "@/lib/types";

/**
 * Which model backend to run on, and whether to reuse recorded answers.
 *
 * The one piece of state that has to outlive a page, so it lives in a context and is
 * persisted - a reload should not silently move a lawyer from the offline backend
 * onto a paid one, and neither should a first visit.
 *
 * It is sent with each request rather than set on the server, so that two browsers
 * can be pointed at different backends and neither can change the other's bill.
 */

const STORAGE_KEY = "lps.backend";

interface BackendState {
  provider: string;
  useCache: boolean;
  settings: Settings | null;
  settingsError: string;
  setProvider: (provider: string) => void;
  setUseCache: (useCache: boolean) => void;
  /** What to send with a request that can spend money. */
  choice: { provider: string; use_cache: boolean };
  docTypeLabel: (code: string) => string;
}

const BackendContext = createContext<BackendState | null>(null);

export function BackendProvider({ children }: { children: React.ReactNode }) {
  const [provider, setProviderState] = useState("");
  const [useCache, setUseCacheState] = useState(true);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [settingsError, setSettingsError] = useState("");

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored) {
      try {
        const saved = JSON.parse(stored) as {
          provider?: string;
          useCache?: boolean;
        };
        if (saved.provider) setProviderState(saved.provider);
        if (typeof saved.useCache === "boolean")
          setUseCacheState(saved.useCache);
      } catch {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    }

    api
      .settings()
      .then((loaded) => {
        setSettings(loaded);
        // Nothing chosen yet: start offline. config.yaml's active backend is
        // whichever key happens to be in .env, and a first visit should not be
        // able to bill for it by clicking Learn.
        setProviderState((current) => current || loaded.offline_provider);
      })
      .catch((error: Error) => setSettingsError(error.message));
  }, []);

  const persist = useCallback(
    (next: { provider: string; useCache: boolean }) => {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    },
    [],
  );

  const setProvider = useCallback(
    (next: string) => {
      setProviderState(next);
      persist({ provider: next, useCache });
    },
    [persist, useCache],
  );

  const setUseCache = useCallback(
    (next: boolean) => {
      setUseCacheState(next);
      persist({ provider, useCache: next });
    },
    [persist, provider],
  );

  const value = useMemo<BackendState>(
    () => ({
      provider,
      useCache,
      settings,
      settingsError,
      setProvider,
      setUseCache,
      choice: { provider, use_cache: useCache },
      docTypeLabel: (code: string) =>
        settings?.doc_types.find((type) => type.code === code)?.label ?? code,
    }),
    [provider, useCache, settings, settingsError, setProvider, setUseCache],
  );

  return (
    <BackendContext.Provider value={value}>{children}</BackendContext.Provider>
  );
}

export function useBackend(): BackendState {
  const context = useContext(BackendContext);
  if (!context)
    throw new Error("useBackend must be used inside BackendProvider.");
  return context;
}
