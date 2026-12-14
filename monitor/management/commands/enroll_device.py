import json
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from dotenv import set_key

from monitor import envsettings

ENROLL_PATH = "/api/device/v1/enroll/"


def enroll_url():
    base = (settings.PUBLIC_SITE_URL or "").strip()
    parsed = urlparse(base)
    local = parsed.hostname in ("localhost", "127.0.0.1")
    if not parsed.hostname or not (parsed.scheme == "https" or (parsed.scheme == "http" and local)):
        raise CommandError(
            "PUBLIC_SITE_URL must be a full address starting with https://. Set it in Settings first.")
    return base.rstrip("/") + ENROLL_PATH


def request_token(url, code, device_name, timeout=15):
    request = urllib.request.Request(
        url, data=json.dumps({"code": code, "device_name": device_name}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "HydroHomie-Hub/1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310 - scheme checked in enroll_url
            body = json.loads(response.read(4000))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(500)).get("error", "")
        except (ValueError, AttributeError):
            detail = ""
        raise CommandError(f"The public site refused the code (HTTP {exc.code}). {detail}".strip()) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise CommandError(f"Cannot reach the public site: {exc}") from None
    token = body.get("token") if isinstance(body, dict) else None
    if not isinstance(token, str) or not token.startswith("hh_"):
        raise CommandError("The public site sent an answer this hub does not understand.")
    return token


class Command(BaseCommand):
    help = ("Trade a one-time enrollment code from the public site's owner screen for this laptop's "
            "own token, and save it as PUBLIC_SITE_TOKEN.")

    def add_arguments(self, parser):
        parser.add_argument("--code", required=True, help="The enrollment code shown on the public site.")
        parser.add_argument("--name", default="", help="A name for this laptop. Default: the computer name.")

    def handle(self, *args, **options):
        code = options["code"].strip()
        name = (options["name"] or socket.gethostname()).strip()[:80]
        if not code:
            raise CommandError("The code is empty.")
        if not name or not name.isprintable():
            raise CommandError("The laptop name must be 1-80 printable characters.")

        token = request_token(enroll_url(), code, name)

        path = envsettings.env_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
        set_key(str(path), "PUBLIC_SITE_TOKEN", token, quote_mode="always")
        self.stdout.write(self.style.SUCCESS(
            f"Enrolled as '{name}'. The token was saved to {path}. Restart the hub app to use it."))
