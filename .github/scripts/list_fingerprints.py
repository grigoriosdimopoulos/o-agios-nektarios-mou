"""Ask Firebase which signing certificates are registered, per app.

The question "is the fingerprint registered?" has cost several rounds, because
the only thing anyone could look at was google-services.json — and that file
carries every app in the project, so searching it for a hash finds the hash
whether it belongs to the app that goes to Play or to the sideload one.

This reads the source instead: for each Android app in the project, the list of
registered certificates and whether each is SHA-1 or SHA-256. Google sign-in
uses SHA-1, so an app with only SHA-256 registered looks configured and refuses
every attempt.

Nothing here is secret. Certificate fingerprints are public — they are inside
every copy of an APK — and the package names are on the store listing.
"""

import json
import sys

import google.auth.transport.requests
from google.oauth2 import service_account
import requests

SCOPES = ["https://www.googleapis.com/auth/firebase"]
BASE = "https://firebase.googleapis.com/v1beta1"
# The package that goes to Play. The other one is the sideload build, and
# mixing them up is the thing this script exists to make impossible.
RELEASE_PACKAGE = "gr.agiosnektarios.village"


def main(sa_path: str) -> int:
    creds = service_account.Credentials.from_service_account_file(sa_path, scopes=SCOPES)
    creds.refresh(google.auth.transport.requests.Request())
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {creds.token}"

    project = json.load(open(sa_path))["project_id"]
    print(f"## Αποτυπώματα δηλωμένα στο `{project}`\n")

    apps = session.get(f"{BASE}/projects/{project}/androidApps", timeout=30)
    if apps.status_code != 200:
        print("Το service account δεν μπόρεσε να διαβάσει τις εφαρμογές "
              f"(HTTP {apps.status_code}).\n")
        print("Χρειάζεται τον ρόλο **Firebase Viewer** ή **Firebase Admin**, και")
        print("ενεργό το *Firebase Management API*, στο Google Cloud Console.\n")
        print("```")
        print(apps.text[:600])
        print("```")
        return 1

    found_sha1_on_release = False

    for app in apps.json().get("apps", []):
        pkg = app.get("packageName", "—")
        app_id = app.get("appId", "—")
        is_release = pkg == RELEASE_PACKAGE
        mark = " ← αυτή πάει στο Play" if is_release else " (το build που βάζεις με το χέρι)"
        print(f"### `{pkg}`{mark}\n")
        print(f"App ID `{app_id}`\n")

        shas = session.get(f"{BASE}/{app['name']}/sha", timeout=30)
        if shas.status_code != 200:
            print(f"Δεν διαβάστηκαν (HTTP {shas.status_code}).\n")
            continue

        rows = shas.json().get("certificates", [])
        if not rows:
            print("**Κανένα αποτύπωμα δηλωμένο.**\n")
            continue

        print("| Τύπος | Αποτύπωμα |")
        print("|---|---|")
        for c in rows:
            kind = c.get("certType", "—")
            print(f"| {kind} | `{c.get('shaHash', '—')}` |")
            if is_release and kind == "SHA_1":
                found_sha1_on_release = True
        print()

    print("---\n")
    if found_sha1_on_release:
        print(f"Υπάρχει **SHA-1** δηλωμένο στο `{RELEASE_PACKAGE}`.\n")
        print("Σύγκρινέ το με αυτό που δείχνει το Play Console →")
        print("Ακεραιότητα εφαρμογής → **App signing key certificate** —")
        print("την πρώτη ενότητα, όχι το *Upload key certificate*.")
        print("Αν διαφέρουν, δηλώθηκε το λάθος από τα δύο πιστοποιητικά.")
    else:
        print(f"**Δεν υπάρχει κανένα SHA-1 δηλωμένο στο `{RELEASE_PACKAGE}`.**\n")
        print("Αυτή είναι η αιτία. Η σύνδεση με Google χρησιμοποιεί το SHA-1·")
        print("ένα σκέτο SHA-256 γίνεται δεκτό από την κονσόλα και δεν κάνει")
        print("τίποτα. Πάρε το SHA-1 από Play Console → Ακεραιότητα εφαρμογής →")
        print("App signing key certificate και πρόσθεσέ το στο Firebase.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
