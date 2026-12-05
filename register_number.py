"""One-time step: register your own number (already added and verified in WhatsApp Manager) for the Cloud API.

    python register_number.py

Reads WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_TOKEN from .env. You type a 6-digit two-step PIN; keep it safe.
"""
import getpass, os, sys
import whatsapp


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    number_id = whatsapp.setting("WHATSAPP_PHONE_NUMBER_ID")
    if not number_id or not whatsapp.setting("WHATSAPP_TOKEN"):
        sys.exit("Fill WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_TOKEN in .env first.")
    pin = getpass.getpass("Choose or enter your 6-digit two-step PIN (typing is hidden): ").strip()
    if not (len(pin) == 6 and pin.isdigit()):
        sys.exit("The PIN must be exactly 6 digits.")
    try:
        result = whatsapp.api(number_id + "/register", {"messaging_product": "whatsapp", "pin": pin})
    except RuntimeError as e:
        sys.exit(str(e))
    print("Registered." if result.get("success") else f"Meta answered: {result}")


if __name__ == "__main__":
    main()
