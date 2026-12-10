from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import gmail_client


def main():
    contacts = gmail_client.load_contacts()
    if not contacts:
        print("No contacts found. Copy contacts.csv.example to contacts.csv first.")
        return

    recipient_name = input("Enter recipient name: ").strip()
    if recipient_name not in contacts:
        print(f"No contact found for {recipient_name}")
        return

    cc = input("CC (optional, comma-separated): ").strip()
    bcc = input("BCC (optional, comma-separated): ").strip()
    subject = input("Enter email subject: ").strip()
    message = input("Enter your message: ").strip()
    gmail_client.send_email(
        to_addrs=contacts[recipient_name],
        cc_addrs=cc,
        bcc_addrs=bcc,
        subject=subject,
        body=message,
    )
    print(f"Email sent successfully to {contacts[recipient_name]}")


if __name__ == "__main__":
    main()
