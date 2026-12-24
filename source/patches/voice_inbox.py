"""Run one inbox read without occupying the desktop's foreground action slot."""
from threading import Thread

from sparky_identity import SessionEnded


def read_inbox(social, task, deliver, retry, expired):
    client, cancel, account = social.client, social.cancel, social.account

    def current():
        return (not cancel.is_set() and social.client is client
                and social.account is account and not social.app._closing)

    def worker():
        try:
            with social.session_lock:
                if not current():
                    return
                result = task(client)
            def finish():
                deliver(result)
        except SessionEnded:
            finish = expired
        except Exception:
            finish = retry
        if current():
            social.app.dispatch_ui(lambda: finish() if current() else None)

    Thread(target=worker, daemon=True, name="sparky-inbox").start()
