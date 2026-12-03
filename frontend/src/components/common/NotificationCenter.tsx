import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Bell,
  CheckCheck,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  X,
  Mail,
  MessageSquare,
  Smartphone,
} from 'lucide-react';
import {
  fetchDeliveryOverview,
  fetchInAppNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  NotificationItem,
  ProviderAvailability,
} from '../../services/notificationApi';
import { fetchCurrentUser } from '../../services/authApi';
import { formatClinicTime, SupportedLanguage } from '../../localization';

export interface NotificationCenterProps {
  currentLanguage: SupportedLanguage;
  isOffline?: boolean;
}

const CHANNEL_ICON: Record<string, React.ReactNode> = {
  SMS: <Smartphone className="w-4 h-4 text-blue-600" />,
  EMAIL: <Mail className="w-4 h-4 text-purple-600" />,
  WHATSAPP: <MessageSquare className="w-4 h-4 text-emerald-600" />,
};

export const NotificationCenter: React.FC<NotificationCenterProps> = ({
  currentLanguage,
  isOffline = false,
}) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [isOpen, setIsOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<'alerts' | 'delivery'>('alerts');

  const checkHasAuthCookie = (): boolean => {
    if (import.meta.env.MODE === 'test') return true;
    return typeof document !== 'undefined' && document.cookie.includes('csrf_token=');
  };
  const [hasAuthCookie, setHasAuthCookie] = useState<boolean>(checkHasAuthCookie);

  useEffect(() => {
    const handleAuthChange = () => {
      const active = checkHasAuthCookie();
      setHasAuthCookie(active);
      if (active) {
        void queryClient.invalidateQueries({ queryKey: ['auth-session-notif'] });
        void queryClient.invalidateQueries({ queryKey: ['in-app-notifications'] });
      } else {
        queryClient.removeQueries({ queryKey: ['auth-session-notif'] });
        queryClient.removeQueries({ queryKey: ['in-app-notifications'] });
      }
    };
    window.addEventListener('clinicflow-auth-changed', handleAuthChange);
    return () => window.removeEventListener('clinicflow-auth-changed', handleAuthChange);
  }, [queryClient]);

  const { data: sessionUser } = useQuery({
    queryKey: ['auth-session-notif'],
    queryFn: fetchCurrentUser,
    enabled: !isOffline && hasAuthCookie && import.meta.env.MODE !== 'test',
    staleTime: 10000,
    retry: false,
  });

  const canPollNotifications =
    !isOffline &&
    hasAuthCookie &&
    (import.meta.env.MODE === 'test' || (Boolean(sessionUser) && sessionUser?.role !== 'TV_DISPLAY'));

  const {
    data: feed,
    isLoading: feedLoading,
    isError: feedError,
    refetch: refetchFeed,
  } = useQuery({
    queryKey: ['in-app-notifications'],
    queryFn: () => fetchInAppNotifications(30),
    enabled: canPollNotifications,
    retry: false,
    refetchInterval: isOpen && canPollNotifications ? 15000 : canPollNotifications ? 30000 : false,
  });

  const {
    data: deliveryOverview,
    isLoading: deliveryLoading,
    isError: deliveryError,
    refetch: refetchDelivery,
  } = useQuery({
    queryKey: ['notification-delivery-overview'],
    queryFn: () => fetchDeliveryOverview(30),
    enabled: isOpen && activeTab === 'delivery' && canPollNotifications,
    retry: false,
  });

  const markReadMutation = useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['in-app-notifications'] });
    },
  });

  const markAllMutation = useMutation({
    mutationFn: markAllNotificationsRead,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['in-app-notifications'] });
    },
  });

  const unreadCount = feed?.unread_count ?? 0;
  const notifications: NotificationItem[] = feed?.notifications ?? [];
  const providers: ProviderAvailability[] = deliveryOverview
    ? Object.values(deliveryOverview.providers)
    : [];
  const deliveryLogs: NotificationItem[] = deliveryOverview?.delivery_logs ?? [];

  const getStatusBadgeClasses = (status: string): string => {
    switch (status) {
      case 'DELIVERED':
      case 'SENT':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200';
      case 'UNAVAILABLE':
        return 'bg-amber-50 text-amber-800 border-amber-200';
      case 'FAILED':
        return 'bg-red-50 text-red-700 border-red-200';
      default:
        return 'bg-slate-100 text-slate-700 border-slate-200';
    }
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-label={t('notifications.bellLabel')}
        aria-expanded={isOpen}
        className="relative min-h-[44px] min-w-[44px] px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 flex items-center justify-center gap-1.5 transition-colors"
      >
        <Bell className="w-5 h-5" />
        <span className="hidden md:inline text-xs font-semibold">
          {t('notifications.title')}
        </span>
        {unreadCount > 0 && (
          <span
            data-testid="unread-notification-badge"
            className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 text-[11px] font-bold rounded-full bg-rose-600 text-white"
          >
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {isOpen && (
        <div
          role="dialog"
          aria-label={t('notifications.panelLabel')}
          className="fixed sm:absolute inset-x-3 sm:inset-x-auto sm:right-0 top-[68px] sm:top-full sm:mt-2 sm:w-[420px] max-h-[80vh] flex flex-col bg-white rounded-2xl border border-slate-200 shadow-2xl z-50 overflow-hidden"
        >
          {/* Drawer Header */}
          <div className="px-4 py-3 border-b border-slate-200 bg-slate-50/80 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                {t('notifications.panelLabel')}
              </h3>
              <p className="text-[11px] text-slate-500">
                {t('notifications.subtitle')}
              </p>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  void refetchFeed();
                  if (activeTab === 'delivery') {
                    void refetchDelivery();
                  }
                }}
                aria-label={t('common.refresh')}
                className="min-h-[44px] min-w-[44px] flex items-center justify-center rounded-lg hover:bg-slate-200/70 text-slate-600"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label={t('common.close')}
                className="min-h-[44px] min-w-[44px] flex items-center justify-center rounded-lg hover:bg-slate-200/70 text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Tabs */}
          <div className="grid grid-cols-2 p-1.5 bg-slate-100 border-b border-slate-200 gap-1">
            <button
              type="button"
              onClick={() => setActiveTab('alerts')}
              className={`min-h-[44px] rounded-xl text-xs font-bold transition-all ${
                activeTab === 'alerts'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {t('notifications.inAppTab')} ({notifications.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('delivery')}
              className={`min-h-[44px] rounded-xl text-xs font-bold transition-all ${
                activeTab === 'delivery'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {t('notifications.deliveryTab')}
            </button>
          </div>

          {/* Content */}
          <div className="overflow-y-auto flex-1 p-3 space-y-2.5">
            {isOffline && (
              <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800 flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{t('pwa.offlineNotice')}</span>
              </div>
            )}

            {activeTab === 'alerts' && (
              <>
                {unreadCount > 0 && (
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={() => markAllMutation.mutate()}
                      disabled={markAllMutation.isPending}
                      className="min-h-[44px] px-3 py-1.5 rounded-lg text-xs font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 flex items-center gap-1.5"
                    >
                      <CheckCheck className="w-4 h-4" />
                      <span>{t('notifications.markAllRead')}</span>
                    </button>
                  </div>
                )}

                {feedLoading && (
                  <p className="text-xs text-slate-500 text-center py-6">
                    {t('common.loading')}
                  </p>
                )}

                {feedError && !isOffline && (
                  <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600 text-center">
                    {t('notifications.signInPrompt')}
                  </div>
                )}

                {!feedLoading && !feedError && notifications.length === 0 && (
                  <p className="text-xs text-slate-500 text-center py-6">
                    {t('notifications.empty')}
                  </p>
                )}

                {notifications.map((item) => (
                  <div
                    key={item.id}
                    className={`rounded-xl border p-3 transition-colors space-y-1.5 ${
                      item.is_read
                        ? 'bg-white border-slate-200'
                        : 'bg-teal-50/50 border-teal-200'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900">
                        {item.title}
                      </span>
                      <span className="text-[10px] font-mono text-slate-500 whitespace-nowrap">
                        {formatClinicTime(item.created_at, currentLanguage)}
                      </span>
                    </div>
                    <p className="text-xs text-slate-700 leading-relaxed">
                      {item.message_body}
                    </p>
                    <div className="flex items-center justify-between pt-1">
                      <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                        {item.notification_type}
                      </span>
                      {!item.is_read && (
                        <button
                          type="button"
                          onClick={() => markReadMutation.mutate(item.id)}
                          className="min-h-[44px] px-2.5 text-xs font-semibold text-teal-700 hover:underline"
                        >
                          {t('notifications.markRead')}
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </>
            )}

            {activeTab === 'delivery' && (
              <>
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    {t('notifications.externalProviders')}
                  </h4>
                  {deliveryLoading && (
                    <p className="text-xs text-slate-500">{t('common.loading')}</p>
                  )}
                  {deliveryError && !isOffline && (
                    <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600">
                      {t('notifications.signInPrompt')}
                    </div>
                  )}
                  {providers.map((prov) => (
                    <div
                      key={prov.channel}
                      className="rounded-xl border border-slate-200 p-3 bg-slate-50/60 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 font-bold text-xs text-slate-900">
                          {CHANNEL_ICON[prov.channel] || null}
                          <span>{prov.channel}</span>
                        </div>
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-bold ${
                            prov.configured
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-amber-50 text-amber-800 border-amber-200'
                          }`}
                        >
                          {prov.configured ? (
                            <CheckCircle2 className="w-3 h-3" />
                          ) : (
                            <AlertTriangle className="w-3 h-3" />
                          )}
                          {prov.configured
                            ? t('notifications.configured')
                            : t('notifications.unavailable')}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-600">{prov.message}</p>
                    </div>
                  ))}
                </div>

                {deliveryLogs.length > 0 && (
                  <div className="space-y-2 pt-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                      {t('notifications.deliveryHistory')}
                    </h4>
                    {deliveryLogs.map((log) => (
                      <div
                        key={log.id}
                        className="rounded-xl border border-slate-200 p-2.5 text-xs space-y-1 bg-white"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-slate-800">
                            {log.channel} • {log.notification_type}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${getStatusBadgeClasses(
                              log.status
                            )}`}
                          >
                            {log.status}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-600">
                          {log.delivery_response || log.message_body}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
