"""Email scanner for detecting promotional/marketing emails."""

import re
from dataclasses import dataclass, field
from typing import Optional

# Known email marketing platforms (sender domains)
MARKETING_PLATFORMS = {
    'mailchimp.com', 'sendgrid.net', 'mailgun.org', 'amazonses.com',
    'constantcontact.com', 'hubspot.com', 'klaviyo.com', 'mailjet.com',
    'postmarkapp.com', 'sparkpostmail.com', 'sendinblue.com', 'convertkit.com',
    'drip.com', 'activecampaign.com', 'getresponse.com', 'aweber.com',
    'campaign-archive.com', 'list-manage.com', 'mcsv.net', 'rsgsv.net',
    'cmail19.com', 'cmail20.com', 'createsend.com', 'bananatag.com',
    'intercom.io', 'intercom-mail.com', 'customer.io', 'mixmax.com',
    'reply.io', 'outreach.io', 'salesloft.com', 'yesware.com',
}

# Promotional keywords in subjects
PROMOTIONAL_KEYWORDS = {
    'unsubscribe', 'newsletter', 'promo', 'discount', 'sale', 'offer',
    'deal', 'coupon', 'free shipping', 'limited time', 'act now',
    'exclusive', 'special offer', 'save', '% off', 'clearance',
    'black friday', 'cyber monday', 'flash sale', 'subscribe',
    'weekly digest', 'daily digest', 'monthly newsletter', 'updates from',
    'new arrivals', 'just in', 'trending', 'recommended for you',
    'your weekly', 'your daily', 'your monthly', 'recap',
}


@dataclass
class EmailCandidate:
    """A promotional email candidate for unsubscription."""
    email_id: str
    thread_id: str
    sender: str
    sender_domain: str
    subject: str
    snippet: str
    confidence_score: float
    signals: list[str] = field(default_factory=list)
    has_list_unsubscribe: bool = False
    unsubscribe_links: list[str] = field(default_factory=list)

    def __hash__(self):
        return hash(self.sender_domain)


@dataclass
class SenderGroup:
    """Group of emails from the same sender for bulk unsubscription."""
    sender: str
    sender_domain: str
    email_count: int
    sample_subjects: list[str]
    confidence_score: float
    signals: list[str]
    has_list_unsubscribe: bool
    unsubscribe_links: list[str]
    email_ids: list[str]


class EmailScanner:
    """Scans emails and identifies promotional content."""

    def __init__(self, contacts: Optional[set[str]] = None):
        """Initialize the scanner.

        Args:
            contacts: Set of email addresses to exclude (user's contacts)
        """
        self.contacts = contacts or set()
        self.replied_threads: set[str] = set()

    def set_replied_threads(self, thread_ids: set[str]):
        """Set threads the user has replied to (to exclude from results).

        Args:
            thread_ids: Set of thread IDs to exclude
        """
        self.replied_threads = thread_ids

    def scan_email(self, email: dict) -> Optional[EmailCandidate]:
        """Scan a single email and determine if it's promotional.

        Args:
            email: Email dictionary from GmailClient

        Returns:
            EmailCandidate if promotional, None otherwise
        """
        headers = email.get('headers', {})
        body = email.get('body', '')

        # Extract sender info
        from_header = headers.get('from', '')
        sender_email = self._extract_email(from_header)
        sender_domain = self._extract_domain(sender_email)

        # Skip if sender is in contacts
        if sender_email.lower() in self.contacts:
            return None

        # Skip if user has replied to this thread
        if email.get('thread_id') in self.replied_threads:
            return None

        # Calculate promotional score
        score = 0.0
        signals = []

        # Primary signals (strong indicators)
        if 'list-unsubscribe' in headers:
            score += 0.4
            signals.append("Has List-Unsubscribe header")

        if self._is_marketing_platform(sender_domain, headers):
            score += 0.3
            signals.append("Sent via marketing platform")

        precedence = headers.get('precedence', '').lower()
        if precedence in ['bulk', 'list', 'junk']:
            score += 0.2
            signals.append(f"Precedence: {precedence}")

        # Check for bulk mail headers
        if 'x-mailer' in headers or 'x-campaign' in headers:
            score += 0.1
            signals.append("Has marketing headers")

        # Secondary signals
        subject = headers.get('subject', '')
        if self._has_promotional_keywords(subject):
            score += 0.15
            signals.append("Promotional keywords in subject")

        if self._has_promotional_keywords(body[:1000]):
            score += 0.1
            signals.append("Promotional keywords in body")

        # Check for unsubscribe links in body
        unsubscribe_links = self._find_unsubscribe_links(body)
        if unsubscribe_links:
            score += 0.1
            signals.append("Has unsubscribe link in body")

        # Skip if score is too low
        if score < 0.3:
            return None

        # Extract unsubscribe links from header
        list_unsubscribe = headers.get('list-unsubscribe', '')
        header_links = self._parse_list_unsubscribe_header(list_unsubscribe)

        return EmailCandidate(
            email_id=email['id'],
            thread_id=email.get('thread_id', ''),
            sender=from_header,
            sender_domain=sender_domain,
            subject=subject,
            snippet=email.get('snippet', ''),
            confidence_score=min(score, 1.0),
            signals=signals,
            has_list_unsubscribe=bool(list_unsubscribe),
            unsubscribe_links=header_links + unsubscribe_links,
        )

    def scan_emails(self, emails: list[dict]) -> list[EmailCandidate]:
        """Scan multiple emails for promotional content.

        Args:
            emails: List of email dictionaries from GmailClient

        Returns:
            List of EmailCandidates sorted by confidence score
        """
        candidates = []

        for email in emails:
            candidate = self.scan_email(email)
            if candidate:
                candidates.append(candidate)

        # Sort by confidence score (highest first)
        candidates.sort(key=lambda c: c.confidence_score, reverse=True)

        return candidates

    def group_by_sender(self, candidates: list[EmailCandidate]) -> list[SenderGroup]:
        """Group candidates by sender domain for bulk operations.

        Args:
            candidates: List of EmailCandidates

        Returns:
            List of SenderGroups sorted by email count
        """
        groups: dict[str, SenderGroup] = {}

        for candidate in candidates:
            domain = candidate.sender_domain

            if domain not in groups:
                groups[domain] = SenderGroup(
                    sender=candidate.sender,
                    sender_domain=domain,
                    email_count=0,
                    sample_subjects=[],
                    confidence_score=candidate.confidence_score,
                    signals=candidate.signals,
                    has_list_unsubscribe=candidate.has_list_unsubscribe,
                    unsubscribe_links=candidate.unsubscribe_links,
                    email_ids=[],
                )

            group = groups[domain]
            group.email_count += 1
            group.email_ids.append(candidate.email_id)

            # Keep up to 3 sample subjects
            if len(group.sample_subjects) < 3 and candidate.subject:
                group.sample_subjects.append(candidate.subject[:60])

            # Update confidence to highest
            if candidate.confidence_score > group.confidence_score:
                group.confidence_score = candidate.confidence_score

            # Merge unsubscribe links
            for link in candidate.unsubscribe_links:
                if link not in group.unsubscribe_links:
                    group.unsubscribe_links.append(link)

        # Sort by email count (most first)
        sorted_groups = sorted(groups.values(), key=lambda g: g.email_count, reverse=True)

        return sorted_groups

    def _extract_email(self, from_header: str) -> str:
        """Extract email address from From header.

        Args:
            from_header: Raw From header value

        Returns:
            Email address
        """
        match = re.search(r'[\w\.-]+@[\w\.-]+\.\w+', from_header)
        return match.group(0).lower() if match else from_header.lower()

    def _extract_domain(self, email: str) -> str:
        """Extract domain from email address.

        Args:
            email: Email address

        Returns:
            Domain portion of email
        """
        if '@' in email:
            return email.split('@')[1].lower()
        return email.lower()

    def _is_marketing_platform(self, domain: str, headers: dict) -> bool:
        """Check if email is from a known marketing platform.

        Args:
            domain: Sender domain
            headers: Email headers

        Returns:
            True if from marketing platform
        """
        # Check sender domain
        for platform in MARKETING_PLATFORMS:
            if platform in domain:
                return True

        # Check received headers for marketing platforms
        received = headers.get('received', '')
        for platform in MARKETING_PLATFORMS:
            if platform in received.lower():
                return True

        # Check return-path
        return_path = headers.get('return-path', '')
        for platform in MARKETING_PLATFORMS:
            if platform in return_path.lower():
                return True

        return False

    def _has_promotional_keywords(self, text: str) -> bool:
        """Check if text contains promotional keywords.

        Args:
            text: Text to check

        Returns:
            True if promotional keywords found
        """
        text_lower = text.lower()
        for keyword in PROMOTIONAL_KEYWORDS:
            if keyword in text_lower:
                return True
        return False

    def _find_unsubscribe_links(self, body: str) -> list[str]:
        """Find unsubscribe links in email body.

        Args:
            body: Email body HTML/text

        Returns:
            List of unsubscribe URLs
        """
        links = []

        # Pattern for unsubscribe links
        patterns = [
            r'href=["\']([^"\']*unsubscribe[^"\']*)["\']',
            r'href=["\']([^"\']*opt-out[^"\']*)["\']',
            r'href=["\']([^"\']*optout[^"\']*)["\']',
            r'href=["\']([^"\']*remove[^"\']*)["\']',
        ]

        for pattern in patterns:
            matches = re.findall(pattern, body, re.IGNORECASE)
            links.extend(matches)

        # Deduplicate while preserving order
        seen = set()
        unique_links = []
        for link in links:
            if link not in seen and link.startswith('http'):
                seen.add(link)
                unique_links.append(link)

        return unique_links[:5]  # Limit to 5 links

    def _parse_list_unsubscribe_header(self, header: str) -> list[str]:
        """Parse List-Unsubscribe header for links.

        Args:
            header: List-Unsubscribe header value

        Returns:
            List of unsubscribe URLs/emails
        """
        if not header:
            return []

        links = []

        # Extract URLs and mailto links from angle brackets
        pattern = r'<([^>]+)>'
        matches = re.findall(pattern, header)

        for match in matches:
            if match.startswith('http') or match.startswith('mailto:'):
                links.append(match)

        return links
