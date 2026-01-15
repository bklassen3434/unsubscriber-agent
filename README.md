# Email Unsubscribe Agent

A CLI tool that scans your Gmail inbox for promotional emails and helps you unsubscribe from them.

## Features

- Connects to Gmail via OAuth2
- Scans emails for promotional patterns (List-Unsubscribe headers, marketing platforms, keywords)
- Groups emails by sender domain
- Shows you a list of promotional senders to review
- Opens unsubscribe links in your browser for you to complete

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/unsubscribe.git
cd unsubscribe
```

2. Create a virtual environment and install dependencies:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

3. Set up Gmail API credentials:
   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Create a new project
   - Enable the **Gmail API**
   - Go to **APIs & Services** → **OAuth consent screen**
     - Select "External" and create
     - Add your email as a test user
   - Go to **APIs & Services** → **Credentials**
     - Click **Create Credentials** → **OAuth client ID**
     - Select **Desktop app**
     - Download the JSON file
   - Save the file as `credentials/credentials.json`

## Usage

```bash
source venv/bin/activate
python main.py
```

The tool will:
1. Open a browser for you to authenticate with Google (first time only)
2. Ask how many days back to scan
3. Scan your emails and detect promotional senders
4. Show you a table of senders with email counts
5. Let you select which ones to unsubscribe from
6. Open each unsubscribe link in your browser

### Example Session

```
╔═══════════════════════════════════════════════════════════╗
║           Email Unsubscribe Agent                         ║
║   Scan your inbox and unsubscribe from promotional mail   ║
╚═══════════════════════════════════════════════════════════╝

Connecting to Gmail...
✓ Authenticated as you@gmail.com

Scan Options
Scan emails from the last N days (5):
Maximum emails to scan (100):
Use batch approval mode? [Y/n]:

Scanning emails from the last 5 days...
✓ Fetched 87 emails
✓ Found 23 promotional emails
✓ From 8 unique senders

╭──────────────────────────────────────╮
│       Promotional Email Senders      │
├──────┬─────────────────────┬─────────┤
│  #   │ Sender              │ Emails  │
├──────┼─────────────────────┼─────────┤
│  1   │ mailchimp.com       │    12   │
│  2   │ newsletter.com      │     8   │
│  3   │ marketing.co        │     3   │
╰──────┴─────────────────────┴─────────╯

Batch Mode
Enter numbers to unsubscribe from (e.g., '1,3,5' or '1-10' or 'all')
Press Enter to keep all subscriptions

Unsubscribe from: 1,2
```

## Project Structure

```
unsubscribe/
├── src/
│   ├── gmail_client.py   # Gmail API authentication & fetching
│   ├── scanner.py        # Promotional email detection
│   ├── extractor.py      # Unsubscribe link extraction
│   ├── unsubscriber.py   # Opens unsubscribe links in browser
│   └── cli.py            # Terminal user interface
├── credentials/          # OAuth credentials (gitignored)
├── main.py               # Entry point
├── requirements.txt
└── README.md
```

## How It Detects Promotional Emails

The scanner uses multiple signals to identify promotional emails:

- **List-Unsubscribe header** - Standard email header for unsubscribe links
- **Known marketing platforms** - Mailchimp, SendGrid, Constant Contact, etc.
- **Precedence headers** - `Precedence: bulk` or `Precedence: list`
- **Promotional keywords** - "newsletter", "unsubscribe", "promo", etc.
- **Unsubscribe links in body** - Links containing "unsubscribe" or "opt-out"

Emails are excluded if:
- The sender is someone you've emailed before
- You've replied to that email thread

## License

MIT
