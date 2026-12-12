"""One-launch browser session, independent from provider and controller secrets."""
import secrets
from threading import Lock


class BrowserSession:
    def __init__(self):
        self.bootstrap=secrets.token_urlsafe(32)
        self.cookie=secrets.token_urlsafe(32)
        self.csrf=secrets.token_urlsafe(32)
        self.used=False; self.lock=Lock()

    def exchange(self,token):
        with self.lock:
            if self.used or not secrets.compare_digest(token,self.bootstrap): return False
            self.used=True; return True

    def authenticated(self,cookie):
        return self.used and bool(cookie) and secrets.compare_digest(cookie,self.cookie)
