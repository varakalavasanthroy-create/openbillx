"""Offline request formatting. Receipt credentials and real recipients never enter the sink."""

from email.message import EmailMessage


def whatsapp_template(destination: str, category: str, value: str):
    """Cloud API messages body for a single body parameter, with distinct test templates."""
    if category not in ("receipt_delivery", "marketing"):
        raise ValueError("Unknown template category")
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": destination,
        "type": "template",
        "template": {
            "name": "receipt_ready_v1" if category == "receipt_delivery" else "merchant_offer_v1",
            "language": {"code": "en_US"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": value}]}],
        },
    }


def format_local(channel, category, message):
    if not message or category not in ("receipt_delivery", "marketing"):
        raise ValueError("Missing category or message")
    utility = category == "receipt_delivery"
    subject = "Your receipt" if utility else "Merchant offer"
    # Reserved test destinations only. Validation of approved provider templates precedes live use.
    if channel == "whatsapp":
        return whatsapp_template(
            "15550100123", category, "https://example.invalid/receipt" if utility else message
        )
    if channel == "email":
        mail = EmailMessage()
        mail["To"] = "sink@example.invalid"
        mail["Subject"] = subject
        mail.set_content(message)
        return {"mime": mail.as_string()}
    if channel == "sms":
        return {"to": "+15550100123", "body": message, "category": category}
    if channel == "push" and not utility:
        return {"title": subject, "body": message, "target": "sandbox"}
    if channel == "local" and not utility:
        return {"title": subject, "body": message}
    raise ValueError("Unsupported delivery channel")
