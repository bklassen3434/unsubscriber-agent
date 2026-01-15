"""Gmail API client with OAuth2 authentication."""

import base64
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Gmail API scopes
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',   # Read emails
    'https://www.googleapis.com/auth/gmail.send',       # Send unsubscribe emails
    'https://www.googleapis.com/auth/gmail.modify',     # Label/archive processed emails
]

# Default paths for credentials
DEFAULT_CREDENTIALS_PATH = Path(__file__).parent.parent / 'credentials' / 'credentials.json'
DEFAULT_TOKEN_PATH = Path(__file__).parent.parent / 'credentials' / 'token.json'


class GmailClient:
    """Client for interacting with Gmail API."""

    def __init__(
        self,
        credentials_path: Optional[Path] = None,
        token_path: Optional[Path] = None
    ):
        """Initialize the Gmail client.

        Args:
            credentials_path: Path to OAuth2 credentials.json from Google Cloud Console
            token_path: Path to store/load the user's access token
        """
        self.credentials_path = credentials_path or DEFAULT_CREDENTIALS_PATH
        self.token_path = token_path or DEFAULT_TOKEN_PATH
        self.service = None
        self.user_email = None

    def authenticate(self) -> bool:
        """Authenticate with Gmail API using OAuth2.

        Returns:
            True if authentication successful, False otherwise
        """
        creds = None

        # Load existing token if available
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)

        # If no valid credentials, start OAuth flow
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                # Refresh expired token
                creds.refresh(Request())
            else:
                # No credentials - need to authenticate
                if not self.credentials_path.exists():
                    print(f"\n❌ Credentials file not found at: {self.credentials_path}")
                    print("\nTo set up Gmail API access:")
                    print("1. Go to https://console.cloud.google.com/")
                    print("2. Create a new project (or select existing)")
                    print("3. Enable the Gmail API")
                    print("4. Go to 'APIs & Services' > 'Credentials'")
                    print("5. Click 'Create Credentials' > 'OAuth client ID'")
                    print("6. Select 'Desktop app' as application type")
                    print("7. Download the JSON file")
                    print(f"8. Save it as: {self.credentials_path}")
                    return False

                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.credentials_path), SCOPES
                )
                creds = flow.run_local_server(port=0)

            # Save credentials for next run
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.token_path, 'w') as token_file:
                token_file.write(creds.to_json())

        # Build the Gmail service
        self.service = build('gmail', 'v1', credentials=creds)

        # Get user's email address
        profile = self.service.users().getProfile(userId='me').execute()
        self.user_email = profile.get('emailAddress')

        return True

    def fetch_emails(
        self,
        max_results: int = 500,
        days_back: int = 30,
        query: str = ""
    ) -> list[dict]:
        """Fetch emails from Gmail.

        Args:
            max_results: Maximum number of emails to fetch
            days_back: Only fetch emails from the last N days
            query: Additional Gmail search query

        Returns:
            List of email dictionaries with id, headers, and body
        """
        if not self.service:
            raise RuntimeError("Not authenticated. Call authenticate() first.")

        # Build query for date filtering
        date_query = f"newer_than:{days_back}d"
        full_query = f"{date_query} {query}".strip()

        emails = []
        page_token = None

        while len(emails) < max_results:
            try:
                results = self.service.users().messages().list(
                    userId='me',
                    q=full_query,
                    maxResults=min(100, max_results - len(emails)),
                    pageToken=page_token
                ).execute()

                messages = results.get('messages', [])
                if not messages:
                    break

                # Fetch full message details for each email
                for msg in messages:
                    email_data = self._get_email_details(msg['id'])
                    if email_data:
                        emails.append(email_data)

                page_token = results.get('nextPageToken')
                if not page_token:
                    break

            except HttpError as error:
                print(f"Error fetching emails: {error}")
                break

        return emails

    def _get_email_details(self, message_id: str) -> Optional[dict]:
        """Get full details of a specific email.

        Args:
            message_id: Gmail message ID

        Returns:
            Dictionary with email details or None if error
        """
        try:
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()

            headers = {}
            for header in message.get('payload', {}).get('headers', []):
                name = header['name'].lower()
                headers[name] = header['value']

            # Extract body
            body = self._extract_body(message.get('payload', {}))

            return {
                'id': message_id,
                'thread_id': message.get('threadId'),
                'headers': headers,
                'body': body,
                'snippet': message.get('snippet', ''),
                'label_ids': message.get('labelIds', []),
            }

        except HttpError as error:
            print(f"Error fetching message {message_id}: {error}")
            return None

    def _extract_body(self, payload: dict) -> str:
        """Extract the body text from an email payload.

        Args:
            payload: Email payload from Gmail API

        Returns:
            Decoded body text (prefers HTML, falls back to plain text)
        """
        body = ""

        if 'body' in payload and payload['body'].get('data'):
            body = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='ignore')

        # Handle multipart messages
        if 'parts' in payload:
            html_body = ""
            text_body = ""

            for part in payload['parts']:
                mime_type = part.get('mimeType', '')

                if mime_type == 'text/html' and part.get('body', {}).get('data'):
                    html_body = base64.urlsafe_b64decode(
                        part['body']['data']
                    ).decode('utf-8', errors='ignore')
                elif mime_type == 'text/plain' and part.get('body', {}).get('data'):
                    text_body = base64.urlsafe_b64decode(
                        part['body']['data']
                    ).decode('utf-8', errors='ignore')
                elif 'parts' in part:
                    # Recursively handle nested parts
                    nested = self._extract_body(part)
                    if nested:
                        html_body = html_body or nested

            # Prefer HTML body for unsubscribe link detection
            body = html_body or text_body or body

        return body

    def send_unsubscribe_email(self, to: str, subject: str = "", body: str = "") -> bool:
        """Send an unsubscribe email.

        Args:
            to: Recipient email address
            subject: Email subject (defaults to "unsubscribe")
            body: Email body (defaults to "unsubscribe")

        Returns:
            True if sent successfully, False otherwise
        """
        if not self.service:
            raise RuntimeError("Not authenticated. Call authenticate() first.")

        subject = subject or "unsubscribe"
        body = body or "unsubscribe"

        message = MIMEText(body)
        message['to'] = to
        message['subject'] = subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode('utf-8')

        try:
            self.service.users().messages().send(
                userId='me',
                body={'raw': raw}
            ).execute()
            return True
        except HttpError as error:
            print(f"Error sending email to {to}: {error}")
            return False

    def get_contacts(self) -> set[str]:
        """Get email addresses from user's contacts (sent emails).

        Returns:
            Set of email addresses the user has sent emails to
        """
        if not self.service:
            raise RuntimeError("Not authenticated. Call authenticate() first.")

        contacts = set()

        try:
            # Get emails from sent folder
            results = self.service.users().messages().list(
                userId='me',
                q='in:sent',
                maxResults=200
            ).execute()

            messages = results.get('messages', [])

            for msg in messages:
                try:
                    message = self.service.users().messages().get(
                        userId='me',
                        id=msg['id'],
                        format='metadata',
                        metadataHeaders=['To', 'Cc']
                    ).execute()

                    for header in message.get('payload', {}).get('headers', []):
                        if header['name'].lower() in ['to', 'cc']:
                            # Extract email addresses
                            addresses = self._parse_email_addresses(header['value'])
                            contacts.update(addresses)

                except HttpError:
                    continue

        except HttpError as error:
            print(f"Error fetching contacts: {error}")

        return contacts

    def _parse_email_addresses(self, header_value: str) -> list[str]:
        """Parse email addresses from a header value.

        Args:
            header_value: Raw header value like "Name <email@example.com>, other@example.com"

        Returns:
            List of email addresses
        """
        import re
        # Match email addresses
        pattern = r'[\w\.-]+@[\w\.-]+\.\w+'
        return re.findall(pattern, header_value.lower())

    def has_replied_to_thread(self, thread_id: str) -> bool:
        """Check if user has replied to a thread.

        Args:
            thread_id: Gmail thread ID

        Returns:
            True if user has sent a message in this thread
        """
        if not self.service:
            raise RuntimeError("Not authenticated. Call authenticate() first.")

        try:
            thread = self.service.users().threads().get(
                userId='me',
                id=thread_id,
                format='metadata',
                metadataHeaders=['From']
            ).execute()

            for message in thread.get('messages', []):
                for header in message.get('payload', {}).get('headers', []):
                    if header['name'].lower() == 'from':
                        if self.user_email and self.user_email.lower() in header['value'].lower():
                            return True

        except HttpError:
            pass

        return False
