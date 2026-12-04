"""Run once on your computer to get a Google Drive refresh token.  pip install google-auth-oauthlib
Usage: python scripts/get_google_token.py client_secret.json"""
import sys
from google_auth_oauthlib.flow import InstalledAppFlow
f = InstalledAppFlow.from_client_secrets_file(sys.argv[1], ["https://www.googleapis.com/auth/drive.file"])
c = f.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nGOOGLE_CLIENT_ID=%s\nGOOGLE_CLIENT_SECRET=%s\nGOOGLE_REFRESH_TOKEN=%s" % (c.client_id, c.client_secret, c.refresh_token))
