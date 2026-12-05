# Give KiyaContact its own WhatsApp number (two-way)

Customer writes to the number → the bot answers on WhatsApp → the chat also appears in the app, where the shopkeeper can type a reply as the shop.

## Choose the number
- **To try it:** use the free test number Meta creates for you. It can only message phones you add in API Setup.
- **For real customers:** use a new SIM. A number already used in the WhatsApp or WhatsApp Business app must have that WhatsApp account deleted before it can be registered.

## Using your own number
1. If the number is on WhatsApp or WhatsApp Business, **back up what you need**, then delete that account in the phone app (Settings > Account > Delete account). This removes its chats and groups.
2. In **WhatsApp Manager > Phone numbers**, add the number, enter a display name and verify it by SMS or call.
3. Put that number's **Phone number ID** (not the test number's) and a token in `.env`.
4. Run `python register_number.py` once and choose a 6-digit PIN.
5. Continue with the steps below (app secret, tunnel, webhook).

## 1. Create the Meta app
1. Go to https://developers.facebook.com and create an app with the use case **Connect with customers through WhatsApp**.
2. Open **API Setup**. Copy the **Phone number ID** and generate an **access token**. Add your own phone as a "To" number.
3. In **App settings > Basic**, copy the **App secret**.

## 2. Fill `.env`
```
WHATSAPP_NUMBER=+15550000000
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_TOKEN=
WHATSAPP_APP_SECRET=
WHATSAPP_VERIFY_TOKEN=
```
`WHATSAPP_NUMBER` is the number customers message. `WHATSAPP_VERIFY_TOKEN` is any long word you invent. Never share this file.

## 3. Start the server and a public address
```
python server.py
```
It should print `WhatsApp: connected. Webhook on port 8001`. In a second terminal (install once with `winget install Cloudflare.cloudflared`):
```
cloudflared tunnel --url http://localhost:8001
```
Only port **8001** goes public. It serves just `/webhook`. **Never tunnel port 8000**: that is the whole shop dashboard.

The free tunnel address changes every time you restart it. For daily use, host the app on a server with a fixed HTTPS address.

## 4. Connect the webhook
In the Meta app: **WhatsApp > Configuration**
- Callback URL: `https://<your-tunnel-address>/webhook`
- Verify token: the same word as `WHATSAPP_VERIFY_TOKEN`
- Subscribe to the **messages** field.

## 5. Test
From your phone, send `2 kg cheeni` to the number. The bot should answer, and the chat should appear in the app.

## Rules and limits
- WhatsApp allows ordinary replies only within **24 hours** of the customer's last message. Later messages (for example a late "delivered" notice) are marked "Not sent" in the app. Sending them needs approved message templates, which are not built.
- The API Setup token is temporary. For a permanent one: **Business settings > System users**, then generate a token with `whatsapp_business_messaging` and `whatsapp_business_management`.
- Real customers may need the Meta app switched to **Live** mode. A real number also needs a display name, verification and registration in WhatsApp Manager. Meta may charge for some messages.
- Shopkeeper replies from the app are text only.
- Docker: also publish port 8001 behind HTTPS.
- Tested against a simulated Meta server only, not yet against real WhatsApp.
