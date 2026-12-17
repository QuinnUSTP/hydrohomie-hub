import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from monitor import resident_sync, sos_sync
from monitor.models import PublishStatus
from monitor.publisher import config_problem, publish_once

RESIDENT_SYNC_SECONDS = 60


class Command(BaseCommand):
    help = ("Send the public snapshot to the public website every few seconds and collect app SOS "
            "requests. Use --once for a single snapshot.")

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Send one snapshot and exit.")

    def handle(self, *args, **options):
        problem = config_problem()
        if problem:
            raise CommandError(problem)
        interval = max(10, int(getattr(settings, "PUBLIC_PUBLISH_INTERVAL", 30)))
        tick = max(2, int(getattr(settings, "PUBLIC_SOS_INTERVAL", 5)))
        self.stdout.write(f"Publishing to {settings.PUBLIC_SITE_URL} every {interval} s and checking "
                          f"for SOS requests every {tick} s. Press Ctrl+C to stop.")
        next_publish = 0.0
        next_residents = 0.0
        last_sos = (True, "")
        try:
            while True:
                close_old_connections()
                if time.monotonic() >= next_publish:
                    ok = publish_once()
                    stamp = timezone.localtime().strftime("%H:%M:%S")
                    if ok:
                        self.stdout.write(f"{stamp} sent")
                        next_publish = time.monotonic() + interval
                    else:
                        error = PublishStatus.load().last_error
                        self.stdout.write(self.style.ERROR(f"{stamp} FAILED: {error}"))
                        if options["once"]:
                            raise CommandError(error)
                        next_publish = time.monotonic() + min(60, interval * 2)
                    if options["once"]:
                        return
                summary = sos_sync.sync_once()
                stamp = timezone.localtime().strftime("%H:%M:%S")
                state = (summary["ok"], summary["error"])
                if summary["new"] or summary["pushed"]:
                    self.stdout.write(f"{stamp} SOS: {summary['new']} new, {summary['pushed']} updates sent")
                if state != last_sos:
                    if summary["ok"]:
                        self.stdout.write(f"{stamp} SOS sync is working again")
                    else:
                        self.stdout.write(self.style.ERROR(f"{stamp} SOS sync FAILED: {summary['error']}"))
                    last_sos = state
                if time.monotonic() >= next_residents:
                    people = resident_sync.sync_once()
                    next_residents = time.monotonic() + RESIDENT_SYNC_SECONDS
                    if people["new"] or people["linked"]:
                        stamp = timezone.localtime().strftime("%H:%M:%S")
                        self.stdout.write(f"{stamp} Residents: {people['new']} new from the app, "
                                          f"{people['linked']} linked")
                    elif not people["ok"]:
                        self.stdout.write(self.style.ERROR(f"Resident sync FAILED: {people['error']}"))
                time.sleep(tick)
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")
