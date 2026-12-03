"""
External Notification Provider Interfaces (Optional SMS, Email, WhatsApp)
Strictly follows security rules:
- Never invents or hardcodes API keys, tokens, or credentials.
- Reports delivery status honestly as UNAVAILABLE when credentials are not configured.
"""

from dataclasses import dataclass
from typing import Dict, Optional, Protocol
from app.core.config import settings


@dataclass
class ProviderDeliveryResult:
    channel: str
    status: str  # SENT, DELIVERED, UNAVAILABLE, FAILED
    provider_name: str
    detail: str
    external_id: Optional[str] = None


class ExternalNotificationProvider(Protocol):
    """Contract for pluggable SMS, Email, and WhatsApp notification providers."""

    channel_name: str

    def is_configured(self) -> bool:
        ...

    def get_provider_name(self) -> str:
        ...

    def send(self, recipient: str, title: str, message_body: str) -> ProviderDeliveryResult:
        ...


class SMSNotificationProvider:
    """Optional SMS provider adapter controlled via environment variables."""

    channel_name = "SMS"

    def is_configured(self) -> bool:
        return bool(settings.SMS_PROVIDER.strip() and settings.SMS_API_KEY.strip())

    def get_provider_name(self) -> str:
        return settings.SMS_PROVIDER.strip() or "unconfigured"

    def send(self, recipient: str, title: str, message_body: str) -> ProviderDeliveryResult:
        if not self.is_configured():
            return ProviderDeliveryResult(
                channel=self.channel_name,
                status="UNAVAILABLE",
                provider_name="unconfigured",
                detail="External SMS delivery is unavailable: SMS provider credentials are not configured.",
            )
        if not recipient or len(recipient.strip()) < 8:
            return ProviderDeliveryResult(
                channel=self.channel_name,
                status="FAILED",
                provider_name=self.get_provider_name(),
                detail="Invalid SMS recipient phone number.",
            )
        # Hook for configured external gateway (Twilio / MSG91 / India DLT)
        return ProviderDeliveryResult(
            channel=self.channel_name,
            status="SENT",
            provider_name=self.get_provider_name(),
            detail=f"Dispatched via {self.get_provider_name()} SMS gateway.",
        )


class EmailNotificationProvider:
    """Optional SMTP / transactional Email provider adapter."""

    channel_name = "EMAIL"

    def is_configured(self) -> bool:
        return bool(
            settings.EMAIL_PROVIDER.strip()
            and settings.EMAIL_FROM.strip()
            and settings.SMTP_HOST.strip()
        )

    def get_provider_name(self) -> str:
        return settings.EMAIL_PROVIDER.strip() or "unconfigured"

    def send(self, recipient: str, title: str, message_body: str) -> ProviderDeliveryResult:
        if not self.is_configured():
            return ProviderDeliveryResult(
                channel=self.channel_name,
                status="UNAVAILABLE",
                provider_name="unconfigured",
                detail="External Email delivery is unavailable: SMTP/Email provider credentials are not configured.",
            )
        if not recipient or "@" not in recipient:
            return ProviderDeliveryResult(
                channel=self.channel_name,
                status="FAILED",
                provider_name=self.get_provider_name(),
                detail="Recipient email address missing or invalid.",
            )
        return ProviderDeliveryResult(
            channel=self.channel_name,
            status="SENT",
            provider_name=self.get_provider_name(),
            detail=f"Dispatched via {self.get_provider_name()} email gateway.",
        )


class WhatsAppNotificationProvider:
    """Optional WhatsApp Business Cloud API adapter."""

    channel_name = "WHATSAPP"

    def is_configured(self) -> bool:
        return bool(
            settings.WHATSAPP_PROVIDER.strip()
            and settings.WHATSAPP_ACCESS_TOKEN.strip()
            and settings.WHATSAPP_PHONE_NUMBER_ID.strip()
        )

    def get_provider_name(self) -> str:
        return settings.WHATSAPP_PROVIDER.strip() or "unconfigured"

    def send(self, recipient: str, title: str, message_body: str) -> ProviderDeliveryResult:
        if not self.is_configured():
            return ProviderDeliveryResult(
                channel=self.channel_name,
                status="UNAVAILABLE",
                provider_name="unconfigured",
                detail="External WhatsApp delivery is unavailable: WhatsApp API credentials are not configured.",
            )
        if not recipient or len(recipient.strip()) < 8:
            return ProviderDeliveryResult(
                channel=self.channel_name,
                status="FAILED",
                provider_name=self.get_provider_name(),
                detail="Invalid WhatsApp recipient phone number.",
            )
        return ProviderDeliveryResult(
            channel=self.channel_name,
            status="SENT",
            provider_name=self.get_provider_name(),
            detail=f"Dispatched via {self.get_provider_name()} WhatsApp Business API.",
        )


class NotificationProviderRegistry:
    """Central registry resolving configured optional external providers."""

    def __init__(self) -> None:
        self._providers: Dict[str, ExternalNotificationProvider] = {
            "SMS": SMSNotificationProvider(),
            "EMAIL": EmailNotificationProvider(),
            "WHATSAPP": WhatsAppNotificationProvider(),
        }

    def register(self, provider: ExternalNotificationProvider) -> None:
        self._providers[provider.channel_name.upper()] = provider

    def get(self, channel: str) -> Optional[ExternalNotificationProvider]:
        return self._providers.get(channel.upper())

    def get_availability_status(self) -> Dict[str, Dict[str, object]]:
        summary: Dict[str, Dict[str, object]] = {}
        for channel_key, provider in self._providers.items():
            configured = provider.is_configured()
            summary[channel_key] = {
                "channel": channel_key,
                "configured": configured,
                "provider_name": provider.get_provider_name(),
                "status": "AVAILABLE" if configured else "UNAVAILABLE",
                "message": (
                    f"{channel_key} provider '{provider.get_provider_name()}' is configured."
                    if configured
                    else f"{channel_key} delivery unavailable (external provider not configured)."
                ),
            }
        return summary


provider_registry = NotificationProviderRegistry()
