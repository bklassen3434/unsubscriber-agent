"""Automated unsubscribe handler."""

import webbrowser
from dataclasses import dataclass
from typing import Optional

from .extractor import UnsubscribeAction, UnsubscribeMethod, UnsubscribeLinkExtractor
from .scanner import SenderGroup


@dataclass
class UnsubscribeResult:
    """Result of an unsubscribe attempt."""
    sender: str
    success: bool
    method_used: UnsubscribeMethod
    error: Optional[str] = None
    opened_browser: bool = False


class Unsubscriber:
    """Handles unsubscription from email senders by opening browser."""

    def __init__(self, gmail_client=None):
        """Initialize the unsubscriber.

        Args:
            gmail_client: GmailClient instance for sending mailto unsubscribes
        """
        self.gmail_client = gmail_client
        self.extractor = UnsubscribeLinkExtractor()

    def unsubscribe(
        self,
        group: SenderGroup,
        headers: Optional[dict] = None,
        dry_run: bool = False
    ) -> UnsubscribeResult:
        """Attempt to unsubscribe from a sender.

        Args:
            group: SenderGroup to unsubscribe from
            headers: Email headers (for List-Unsubscribe parsing)
            dry_run: If True, don't actually unsubscribe

        Returns:
            UnsubscribeResult with outcome
        """
        # Get the best unsubscribe action
        action = self.extractor.extract_unsubscribe_action(
            headers or {},
            group.unsubscribe_links
        )

        if not action:
            return UnsubscribeResult(
                sender=group.sender_domain,
                success=False,
                method_used=UnsubscribeMethod.BROWSER,
                error="No unsubscribe method found",
            )

        if dry_run:
            return UnsubscribeResult(
                sender=group.sender_domain,
                success=True,
                method_used=action.method,
                error="[DRY RUN] Would unsubscribe",
            )

        # Always open browser for HTTP links
        if action.url:
            return self._browser_unsubscribe(group.sender_domain, action)
        elif action.method == UnsubscribeMethod.MAILTO:
            # Send email if no URL available
            return self._mailto_unsubscribe(group.sender_domain, action)
        else:
            return UnsubscribeResult(
                sender=group.sender_domain,
                success=False,
                method_used=action.method,
                error="No unsubscribe URL found",
            )

    def _mailto_unsubscribe(
        self,
        sender: str,
        action: UnsubscribeAction
    ) -> UnsubscribeResult:
        """Send unsubscribe email.

        Args:
            sender: Sender domain
            action: UnsubscribeAction with email details

        Returns:
            UnsubscribeResult
        """
        if not self.gmail_client:
            return UnsubscribeResult(
                sender=sender,
                success=False,
                method_used=UnsubscribeMethod.MAILTO,
                error="Gmail client not available",
            )

        if not action.email:
            return UnsubscribeResult(
                sender=sender,
                success=False,
                method_used=UnsubscribeMethod.MAILTO,
                error="No email address",
            )

        try:
            success = self.gmail_client.send_unsubscribe_email(
                to=action.email,
                subject=action.subject or "unsubscribe",
                body=action.body or "unsubscribe",
            )

            return UnsubscribeResult(
                sender=sender,
                success=success,
                method_used=UnsubscribeMethod.MAILTO,
                error=None if success else "Failed to send email",
            )

        except Exception as e:
            return UnsubscribeResult(
                sender=sender,
                success=False,
                method_used=UnsubscribeMethod.MAILTO,
                error=str(e),
            )

    def _browser_unsubscribe(
        self,
        sender: str,
        action: UnsubscribeAction
    ) -> UnsubscribeResult:
        """Open unsubscribe URL in browser.

        Args:
            sender: Sender domain
            action: UnsubscribeAction with URL

        Returns:
            UnsubscribeResult
        """
        if not action.url:
            return UnsubscribeResult(
                sender=sender,
                success=False,
                method_used=UnsubscribeMethod.BROWSER,
                error="No URL available",
            )

        try:
            webbrowser.open(action.url)
            return UnsubscribeResult(
                sender=sender,
                success=True,
                method_used=UnsubscribeMethod.BROWSER,
                opened_browser=True,
            )
        except Exception as e:
            return UnsubscribeResult(
                sender=sender,
                success=False,
                method_used=UnsubscribeMethod.BROWSER,
                error=str(e),
            )
