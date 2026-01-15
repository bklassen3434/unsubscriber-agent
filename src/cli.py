"""CLI interface for the unsubscribe agent."""

from dataclasses import dataclass

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box

from .scanner import SenderGroup


@dataclass
class ApprovalResult:
    """Result of user approval process."""
    approved: list[SenderGroup]
    skipped: list[SenderGroup]


class CLI:
    """Command-line interface for the unsubscribe agent."""

    def __init__(self):
        self.console = Console()

    def print_banner(self):
        """Print the application banner."""
        banner = """
╔═══════════════════════════════════════════════════════════╗
║           Email Unsubscribe Agent                         ║
║   Scan your inbox and unsubscribe from promotional mail   ║
╚═══════════════════════════════════════════════════════════╝
        """
        self.console.print(banner, style="bold cyan")

    def print_status(self, message: str, style: str = ""):
        """Print a status message."""
        self.console.print(f"\n{message}", style=style)

    def print_success(self, message: str):
        """Print a success message."""
        self.console.print(f"[green]✓[/green] {message}")

    def print_error(self, message: str):
        """Print an error message."""
        self.console.print(f"[red]✗[/red] {message}")

    def print_warning(self, message: str):
        """Print a warning message."""
        self.console.print(f"[yellow]![/yellow] {message}")

    def create_progress(self, description: str) -> Progress:
        """Create a progress indicator."""
        return Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=self.console,
        )

    def display_sender_table(self, groups: list[SenderGroup]):
        """Display a table of sender groups.

        Args:
            groups: List of SenderGroups to display
        """
        table = Table(
            title="Promotional Email Senders",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold magenta",
        )

        table.add_column("#", style="dim", width=4)
        table.add_column("Sender", style="cyan", max_width=40)
        table.add_column("Emails", justify="right", style="green")

        for i, group in enumerate(groups, 1):
            table.add_row(
                str(i),
                group.sender_domain,
                str(group.email_count),
            )

        self.console.print()
        self.console.print(table)

    def display_sender_details(self, group: SenderGroup, index: int):
        """Display detailed info about a sender.

        Args:
            group: SenderGroup to display
            index: Display index (1-based)
        """
        details = f"""
[bold]Sender:[/bold] {group.sender}
[bold]Domain:[/bold] {group.sender_domain}
[bold]Email Count:[/bold] {group.email_count}
[bold]Confidence:[/bold] {group.confidence_score * 100:.0f}%

[bold]Detection Signals:[/bold]
"""
        for signal in group.signals:
            details += f"  • {signal}\n"

        details += f"""
[bold]Sample Subjects:[/bold]
"""
        for subject in group.sample_subjects:
            details += f"  • {subject}\n"

        if group.unsubscribe_links:
            details += f"""
[bold]Unsubscribe Links:[/bold]
"""
            for link in group.unsubscribe_links[:3]:
                # Truncate long links
                display_link = link[:70] + "..." if len(link) > 70 else link
                details += f"  • {display_link}\n"

        panel = Panel(
            details.strip(),
            title=f"[bold]Sender #{index}[/bold]",
            border_style="cyan",
        )
        self.console.print(panel)

    def get_approval(
        self,
        groups: list[SenderGroup],
        batch_mode: bool = False
    ) -> ApprovalResult:
        """Get user approval for unsubscribing from senders.

        Args:
            groups: List of SenderGroups to review
            batch_mode: If True, ask for all at once

        Returns:
            ApprovalResult with approved and skipped senders
        """
        if not groups:
            return ApprovalResult(approved=[], skipped=[])

        self.display_sender_table(groups)

        if batch_mode:
            return self._batch_approval(groups)
        else:
            return self._individual_approval(groups)

    def _batch_approval(self, groups: list[SenderGroup]) -> ApprovalResult:
        """Batch approval mode - approve/skip all or by range.

        Args:
            groups: List of SenderGroups

        Returns:
            ApprovalResult
        """
        self.console.print("\n[bold]Batch Mode[/bold]")
        self.console.print("Enter numbers to unsubscribe from (e.g., '1,3,5' or '1-10' or 'all')")
        self.console.print("Press Enter to keep all subscriptions")

        response = Prompt.ask("\nUnsubscribe from")

        if not response or response.lower() == 'none':
            return ApprovalResult(approved=[], skipped=groups)

        if response.lower() == 'all':
            return ApprovalResult(approved=groups, skipped=[])

        # Parse selection
        selected_indices = self._parse_selection(response, len(groups))

        approved = []
        skipped = []

        for i, group in enumerate(groups):
            if i in selected_indices:
                approved.append(group)
            else:
                skipped.append(group)

        return ApprovalResult(approved=approved, skipped=skipped)

    def _individual_approval(self, groups: list[SenderGroup]) -> ApprovalResult:
        """Individual approval mode - review each sender.

        Args:
            groups: List of SenderGroups

        Returns:
            ApprovalResult
        """
        approved = []
        skipped = []

        self.console.print("\n[bold]Individual Review Mode[/bold]")
        self.console.print("Commands: [green]y[/green]=unsubscribe, [red]n[/red]=keep, "
                         "[cyan]v[/cyan]=view details, [yellow]a[/yellow]=unsubscribe from all remaining, "
                         "[dim]q[/dim]=quit\n")

        for i, group in enumerate(groups, 1):
            self.console.print(f"\n[bold]({i}/{len(groups)})[/bold] {group.sender_domain} "
                             f"- {group.email_count} emails")

            while True:
                action = Prompt.ask(
                    "Action",
                    choices=["y", "n", "v", "a", "q"],
                    default="n"
                )

                if action == "y":
                    approved.append(group)
                    self.print_success(f"Will unsubscribe: {group.sender_domain}")
                    break
                elif action == "n":
                    skipped.append(group)
                    break
                elif action == "v":
                    self.display_sender_details(group, i)
                elif action == "a":
                    # Unsubscribe from all remaining
                    approved.append(group)
                    approved.extend(groups[i:])
                    self.print_success(f"Will unsubscribe from {len(groups) - i + 1} remaining senders")
                    return ApprovalResult(approved=approved, skipped=skipped)
                elif action == "q":
                    # Skip all remaining
                    skipped.append(group)
                    skipped.extend(groups[i:])
                    return ApprovalResult(approved=approved, skipped=skipped)

        return ApprovalResult(approved=approved, skipped=skipped)

    def _parse_selection(self, selection: str, max_index: int) -> set[int]:
        """Parse a selection string into indices.

        Args:
            selection: Selection string like "1,3,5-10"
            max_index: Maximum valid index

        Returns:
            Set of 0-based indices
        """
        indices = set()

        parts = selection.replace(' ', '').split(',')

        for part in parts:
            if '-' in part:
                # Range
                try:
                    start, end = part.split('-')
                    for i in range(int(start), int(end) + 1):
                        if 1 <= i <= max_index:
                            indices.add(i - 1)  # Convert to 0-based
                except ValueError:
                    pass
            else:
                # Single number
                try:
                    i = int(part)
                    if 1 <= i <= max_index:
                        indices.add(i - 1)  # Convert to 0-based
                except ValueError:
                    pass

        return indices

    def confirm_unsubscribe(self, count: int) -> bool:
        """Confirm before unsubscribing.

        Args:
            count: Number of senders to unsubscribe from

        Returns:
            True if user confirms
        """
        return Confirm.ask(
            f"\n[bold]Unsubscribe from {count} sender(s)?[/bold]",
            default=True
        )

    def display_results(
        self,
        successful: list[str],
        failed: list[tuple[str, str]]
    ):
        """Display unsubscribe results.

        Args:
            successful: List of successfully unsubscribed senders
            failed: List of (sender, error) tuples
        """
        self.console.print()

        if successful:
            self.console.print(Panel(
                "\n".join(f"[green]✓[/green] {s}" for s in successful),
                title="[bold green]Successfully Unsubscribed[/bold green]",
                border_style="green",
            ))

        if failed:
            self.console.print(Panel(
                "\n".join(f"[red]✗[/red] {s}: {e}" for s, e in failed),
                title="[bold red]Failed[/bold red]",
                border_style="red",
            ))

        # Summary
        total = len(successful) + len(failed)
        self.console.print(f"\n[bold]Summary:[/bold] {len(successful)}/{total} successful")

    def ask_scan_options(self) -> dict:
        """Ask user for scan options.

        Returns:
            Dictionary with scan options
        """
        self.console.print("\n[bold]Scan Options[/bold]")

        days = Prompt.ask(
            "Scan emails from the last N days",
            default="5"
        )

        try:
            days = int(days)
        except ValueError:
            days = 5

        max_emails = Prompt.ask(
            "Maximum emails to scan",
            default="100"
        )

        try:
            max_emails = int(max_emails)
        except ValueError:
            max_emails = 100

        batch_mode = Confirm.ask(
            "Use batch approval mode?",
            default=True
        )

        return {
            'days_back': days,
            'max_results': max_emails,
            'batch_mode': batch_mode,
        }
