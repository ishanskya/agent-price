import httpx


class Pushover:
    def __init__(self, token: str, user: str, *, transport=None):
        self._token = token
        self._user = user
        self._transport = transport

    def send(self, message: str, url: str) -> None:
        with httpx.Client(transport=self._transport, timeout=10, trust_env=False) as client:
            response = client.post(
                "https://api.pushover.net/1/messages.json",
                data={
                    "token": self._token,
                    "user": self._user,
                    "message": message,
                    "title": "CapStone deal",
                    "url": url,
                    "url_title": "View original offer",
                },
            )
        if response.status_code != 200 or response.json().get("status") != 1:
            raise RuntimeError("Notification not accepted")
