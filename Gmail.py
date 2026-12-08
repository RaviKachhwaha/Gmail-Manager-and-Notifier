import smtplib
import csv
import config_manager

GMAIL_USER = "your_email@gmail.com"
GMAIL_PASS = "xxxx xxxx xxxx xxxx"  # Use an App Password, not your main password

_PLACEHOLDER_USERS = {"", "your_email@gmail.com", "yourname@gmail.com"}
_PLACEHOLDER_PASSES = {"", "xxxx xxxx xxxx xxxx", "your_app_password"}


def _get_credentials():
    cfg = config_manager.load_config()
    user = str(cfg.get("gmail_user") or "").strip()
    pw = str(cfg.get("gmail_pass") or "").strip()
    if not user and GMAIL_USER not in _PLACEHOLDER_USERS:
        user = GMAIL_USER
    if not pw and GMAIL_PASS not in _PLACEHOLDER_PASSES:
        pw = GMAIL_PASS
    return user, pw


def load_contacts(filename):
    contacts = {}
    with open(filename, mode="r", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        headers = reader.fieldnames or []
        if "Name" not in headers or "Email" not in headers:
            raise KeyError("CSV file must contain 'Name' and 'Email' headers")
        for row in reader:
            contacts[row["Name"].strip()] = row["Email"].strip()
    return contacts


def send_email(recipient_email, subject, message):
    user, pw = _get_credentials()
    if not user or not pw:
        print("Gmail credentials are not configured yet.")
        return
    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(user, pw)
            email_message = f"Subject: {subject}\n\n{message}"
            server.sendmail(user, recipient_email, email_message)
        print(f"Email sent successfully to {recipient_email}")
    except Exception as e:
        print(f"Failed to send email: {e}")


def main():
    contacts = load_contacts("contacts.csv")
    recipient_name = input("Enter recipient name: ").strip()

    if recipient_name in contacts:
        subject = input("Enter email subject: ").strip()
        message = input("Enter your message: ").strip()
        send_email(contacts[recipient_name], subject, message)
    else:
        print(f"No contact found for {recipient_name}")


if __name__ == "__main__":
    main()
