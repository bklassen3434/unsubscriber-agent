#!/usr/bin/env python3
"""Email Unsubscribe Agent - Main entry point."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.gmail_client import GmailClient
from src.scanner import EmailScanner
from src.cli import CLI
from src.unsubscriber import Unsubscriber


def main():
    """Main entry point for the unsubscribe agent."""
    cli = CLI()
    cli.print_banner()

    # Step 1: Authenticate with Gmail
    cli.print_status("Connecting to Gmail...", style="bold")

    gmail = GmailClient()
    if not gmail.authenticate():
        cli.print_error("Failed to authenticate with Gmail")
        cli.print_status("\nPlease set up Gmail API credentials and try again.")
        return 1

    cli.print_success(f"Authenticated as {gmail.user_email}")

    # Step 2: Get scan options from user
    options = cli.ask_scan_options()

    # Step 3: Fetch emails
    cli.print_status(f"\nScanning emails from the last {options['days_back']} days...", style="bold")

    with cli.create_progress("Fetching emails...") as progress:
        task = progress.add_task("Fetching emails...", total=None)

        emails = gmail.fetch_emails(
            max_results=options['max_results'],
            days_back=options['days_back'],
        )

        progress.update(task, completed=True)

    if not emails:
        cli.print_warning("No emails found in the specified time range.")
        return 0

    cli.print_success(f"Fetched {len(emails)} emails")

    # Step 4: Get user's contacts (to exclude from results)
    cli.print_status("\nBuilding contact list to exclude personal emails...", style="dim")

    contacts = gmail.get_contacts()
    cli.print_status(f"Found {len(contacts)} contacts to exclude", style="dim")

    # Step 5: Scan for promotional emails
    cli.print_status("\nAnalyzing emails for promotional content...", style="bold")

    scanner = EmailScanner(contacts=contacts)

    # Check replied threads for a sample of emails
    thread_ids = {e.get('thread_id') for e in emails if e.get('thread_id')}
    replied_threads = set()

    # Sample check for performance (full check would be slow)
    sample_threads = list(thread_ids)[:100]
    for thread_id in sample_threads:
        if gmail.has_replied_to_thread(thread_id):
            replied_threads.add(thread_id)

    scanner.set_replied_threads(replied_threads)

    # Scan emails
    candidates = scanner.scan_emails(emails)

    if not candidates:
        cli.print_warning("No promotional emails found!")
        cli.print_status("Your inbox is already clean, or the detection needs tuning.")
        return 0

    cli.print_success(f"Found {len(candidates)} promotional emails")

    # Step 6: Group by sender
    groups = scanner.group_by_sender(candidates)
    cli.print_success(f"From {len(groups)} unique senders")

    # Step 7: Get user approval
    cli.print_status("\n" + "=" * 50, style="bold")
    cli.print_status("Review the senders below and approve unsubscriptions", style="bold")
    cli.print_status("=" * 50, style="bold")

    result = cli.get_approval(groups, batch_mode=options['batch_mode'])

    if not result.approved:
        cli.print_status("\nNo senders approved for unsubscription.")
        return 0

    # Step 8: Confirm before unsubscribing
    if not cli.confirm_unsubscribe(len(result.approved)):
        cli.print_status("\nUnsubscribe cancelled.")
        return 0

    # Step 9: Unsubscribe
    cli.print_status("\nUnsubscribing...", style="bold")

    unsubscriber = Unsubscriber(gmail_client=gmail)

    successful = []
    failed = []

    with cli.create_progress("Unsubscribing...") as progress:
        task = progress.add_task("Processing...", total=len(result.approved))

        for group in result.approved:
            progress.update(task, description=f"Processing {group.sender_domain}...")

            unsub_result = unsubscriber.unsubscribe(group)

            if unsub_result.success:
                if unsub_result.opened_browser:
                    successful.append(f"{group.sender_domain} (opened in browser)")
                else:
                    successful.append(group.sender_domain)
            else:
                failed.append((group.sender_domain, unsub_result.error or "Unknown error"))

            progress.advance(task)

    # Step 10: Display results
    cli.display_results(successful, failed)

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nCancelled by user.")
        sys.exit(1)
