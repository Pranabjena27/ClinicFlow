import { apiClient, ApiResponse } from './api';

export type NotificationEventType =
  | 'BOOKING_CONFIRMATION'
  | 'APPOINTMENT_CANCELLATION'
  | 'QUEUE_CHANGED'
  | 'TOKEN_CALLED'
  | 'FOLLOW_UP_REMINDER';

export type NotificationChannel = 'IN_APP' | 'SMS' | 'EMAIL' | 'WHATSAPP';

export interface NotificationItem {
  id: string;
  clinic_id: string;
  user_id?: string | null;
  patient_id?: string | null;
  channel: NotificationChannel | string;
  notification_type: NotificationEventType | string;
  title: string;
  recipient: string;
  message_body: string;
  status: 'DELIVERED' | 'SENT' | 'UNAVAILABLE' | 'FAILED' | 'PENDING' | string;
  provider_name?: string | null;
  reference_type?: string | null;
  reference_id?: string | null;
  target_role?: string | null;
  is_read: boolean;
  read_at?: string | null;
  sent_at?: string | null;
  delivery_response?: string | null;
  created_at: string;
}

export interface InAppNotificationFeed {
  unread_count: number;
  notifications: NotificationItem[];
}

export interface ProviderAvailability {
  channel: string;
  configured: boolean;
  provider_name: string;
  status: 'AVAILABLE' | 'UNAVAILABLE';
  message: string;
}

export interface NotificationDeliveryOverview {
  providers: Record<string, ProviderAvailability>;
  total_logs: number;
  delivery_logs: NotificationItem[];
}

export const fetchInAppNotifications = async (
  limit = 40
): Promise<InAppNotificationFeed> => {
  const response = await apiClient.get<ApiResponse<InAppNotificationFeed>>(
    `/api/v1/notifications/in-app?limit=${limit}`
  );
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.message || 'Failed to load in-app notifications');
  }
  return response.data.data;
};

export const markNotificationRead = async (
  notificationId: string
): Promise<NotificationItem> => {
  const response = await apiClient.patch<ApiResponse<NotificationItem>>(
    `/api/v1/notifications/${notificationId}/read`
  );
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.message || 'Failed to mark notification read');
  }
  return response.data.data;
};

export const markAllNotificationsRead = async (): Promise<number> => {
  const response = await apiClient.post<ApiResponse<{ marked_count: number }>>(
    '/api/v1/notifications/mark-all-read'
  );
  return response.data.data?.marked_count ?? 0;
};

export const fetchDeliveryOverview = async (
  limit = 40
): Promise<NotificationDeliveryOverview> => {
  const response = await apiClient.get<ApiResponse<NotificationDeliveryOverview>>(
    `/api/v1/notifications/delivery-logs?limit=${limit}`
  );
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.message || 'Failed to load delivery overview');
  }
  return response.data.data;
};
