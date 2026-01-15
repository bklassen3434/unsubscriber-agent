"""Unsubscribe link extractor and parser."""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional
from urllib.parse import urlparse


class UnsubscribeMethod(Enum):
    """Method for unsubscribing from emails."""
    HTTP_GET = "http_get"       # Simple HTTP GET request
    MAILTO = "mailto"           # Send email to unsubscribe
    BROWSER = "browser"         # Open in browser


@dataclass
class UnsubscribeAction:
    """Represents an unsubscribe action to take."""
    method: UnsubscribeMethod
    url: Optional[str] = None
    email: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None


class UnsubscribeLinkExtractor:
    """Extracts and parses unsubscribe mechanisms from emails."""

    def extract_unsubscribe_action(
        self,
        headers: dict,
        body_links: list[str]
    ) -> Optional[UnsubscribeAction]:
        """Extract the best unsubscribe action from an email.

        Args:
            headers: Email headers dictionary
            body_links: Unsubscribe links found in email body

        Returns:
            UnsubscribeAction or None if no method found
        """
        # First, check for List-Unsubscribe header (most reliable)
        list_unsub = headers.get('list-unsubscribe', '')

        if list_unsub:
            action = self._parse_list_unsubscribe(list_unsub)
            if action:
                return action

        # Fall back to body links
        if body_links:
            return self._best_body_link(body_links)

        return None

    def _parse_list_unsubscribe(self, header: str) -> Optional[UnsubscribeAction]:
        """Parse List-Unsubscribe header.

        Args:
            header: List-Unsubscribe header value

        Returns:
            UnsubscribeAction or None
        """
        # Extract links from angle brackets
        pattern = r'<([^>]+)>'
        matches = re.findall(pattern, header)

        http_url = None
        mailto_link = None

        for link in matches:
            if link.startswith('http://') or link.startswith('https://'):
                http_url = link
            elif link.startswith('mailto:'):
                mailto_link = link

        # Prefer HTTP URL over mailto
        if http_url:
            return UnsubscribeAction(
                method=UnsubscribeMethod.BROWSER,
                url=http_url,
            )

        # Fall back to mailto
        if mailto_link:
            return self._parse_mailto(mailto_link)

        return None

    def _parse_mailto(self, mailto_link: str) -> UnsubscribeAction:
        """Parse a mailto: unsubscribe link.

        Args:
            mailto_link: mailto: URL

        Returns:
            UnsubscribeAction for sending email
        """
        # Remove mailto: prefix
        rest = mailto_link[7:]  # len('mailto:') == 7

        # Split email from parameters
        if '?' in rest:
            email, params = rest.split('?', 1)
            # Parse query parameters
            parsed = {}
            for param in params.split('&'):
                if '=' in param:
                    key, value = param.split('=', 1)
                    parsed[key.lower()] = value
            subject = parsed.get('subject', 'unsubscribe')
            body = parsed.get('body', 'unsubscribe')
        else:
            email = rest
            subject = 'unsubscribe'
            body = 'unsubscribe'

        return UnsubscribeAction(
            method=UnsubscribeMethod.MAILTO,
            email=email,
            subject=subject,
            body=body,
        )

    def _best_body_link(self, links: list[str]) -> Optional[UnsubscribeAction]:
        """Select the best unsubscribe link from body links.

        Args:
            links: List of unsubscribe URLs from email body

        Returns:
            UnsubscribeAction or None
        """
        if not links:
            return None

        # Score links by reliability
        scored_links = []

        for link in links:
            score = 0
            parsed = urlparse(link)

            # Prefer HTTPS
            if parsed.scheme == 'https':
                score += 2

            # Prefer known unsubscribe patterns
            if 'unsubscribe' in link.lower():
                score += 3
            if 'opt-out' in link.lower() or 'optout' in link.lower():
                score += 1

            # Deprioritize tracking links
            if 'click' in parsed.netloc.lower() and 'unsubscribe' not in link.lower():
                score -= 1

            scored_links.append((score, link))

        # Sort by score (highest first)
        scored_links.sort(key=lambda x: x[0], reverse=True)

        best_link = scored_links[0][1]

        return UnsubscribeAction(
            method=UnsubscribeMethod.BROWSER,
            url=best_link,
        )
