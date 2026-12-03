import { useCallback, useEffect, useState } from 'react';

export interface BeforeInstallPromptEvent extends Event {
  readonly platforms: string[];
  readonly userChoice: Promise<{
    outcome: 'accepted' | 'dismissed';
    platform: string;
  }>;
  prompt: () => Promise<void>;
}

export type NetworkConnectionState = 'online' | 'offline' | 'reconnecting';

export interface UsePWAInstallAndNetworkOptions {
  onReconnect?: () => Promise<void> | void;
}

export interface PWAInstallAndNetworkResult {
  canInstall: boolean;
  isInstalled: boolean;
  installOutcome: 'accepted' | 'dismissed' | null;
  promptInstall: () => Promise<'accepted' | 'dismissed' | 'unavailable'>;
  networkState: NetworkConnectionState;
  isOffline: boolean;
  isReconnecting: boolean;
  triggerManualReconnect: () => Promise<void>;
}

function detectStandalone(): boolean {
  if (typeof window === 'undefined') return false;
  const nav = window.navigator as Navigator & { standalone?: boolean };
  const mq = typeof window.matchMedia === 'function'
    ? window.matchMedia('(display-mode: standalone)').matches
    : false;
  return Boolean(mq || nav.standalone);
}

export function usePWAInstallAndNetwork(
  options: UsePWAInstallAndNetworkOptions = {}
): PWAInstallAndNetworkResult {
  const { onReconnect } = options;
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [isInstalled, setIsInstalled] = useState<boolean>(detectStandalone);
  const [installOutcome, setInstallOutcome] = useState<'accepted' | 'dismissed' | null>(null);
  const [networkState, setNetworkState] = useState<NetworkConnectionState>(() =>
    typeof navigator !== 'undefined' && navigator.onLine === false ? 'offline' : 'online'
  );

  const runReconnect = useCallback(async () => {
    setNetworkState('reconnecting');
    try {
      if (onReconnect) {
        await onReconnect();
      }
      setNetworkState(
        typeof navigator !== 'undefined' && navigator.onLine === false ? 'offline' : 'online'
      );
    } catch {
      setNetworkState(
        typeof navigator !== 'undefined' && navigator.onLine === false ? 'offline' : 'online'
      );
    }
  }, [onReconnect]);

  useEffect(() => {
    const handleBeforeInstallPrompt = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };

    const handleAppInstalled = () => {
      setDeferredPrompt(null);
      setIsInstalled(true);
      setInstallOutcome('accepted');
    };

    const handleOffline = () => {
      setNetworkState('offline');
    };

    const handleOnline = () => {
      void runReconnect();
    };

    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
    window.addEventListener('appinstalled', handleAppInstalled);
    window.addEventListener('offline', handleOffline);
    window.addEventListener('online', handleOnline);

    return () => {
      window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
      window.removeEventListener('appinstalled', handleAppInstalled);
      window.removeEventListener('offline', handleOffline);
      window.removeEventListener('online', handleOnline);
    };
  }, [runReconnect]);

  const promptInstall = useCallback(async (): Promise<'accepted' | 'dismissed' | 'unavailable'> => {
    if (!deferredPrompt) {
      return 'unavailable';
    }
    await deferredPrompt.prompt();
    const choice = await deferredPrompt.userChoice;
    setInstallOutcome(choice.outcome);
    if (choice.outcome === 'accepted') {
      setDeferredPrompt(null);
      setIsInstalled(true);
    }
    return choice.outcome;
  }, [deferredPrompt]);

  return {
    canInstall: deferredPrompt !== null && !isInstalled,
    isInstalled,
    installOutcome,
    promptInstall,
    networkState,
    isOffline: networkState === 'offline',
    isReconnecting: networkState === 'reconnecting',
    triggerManualReconnect: runReconnect,
  };
}
