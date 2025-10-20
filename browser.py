from tls_client import Session
from loguru import logger
from requests import get
from time import sleep



class Browser:

    LOYALTY_IDS = {
        "websiteId": "32afc5c9-f0fb-4938-9572-775dee0b4a2b",
        "organizationId": "26a1764f-5637-425e-89fa-2f3fb86e758c",
    }

    def __init__(self, proxy: str):
        self.proxy = proxy
        self.session = self.get_new_session()
        self.session.headers.update({
            "Origin": "https://x.com",
            "Referer": "https://x.com",
        })


    def get_new_session(self):
        session = Session(
            client_identifier="safari_16_0",
            random_tls_extension_order=True
        )
        session.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36"

        if self.proxy:
            session.proxies.update({'http': self.proxy, 'https': self.proxy})

        return session

    def send_request(self, **kwargs):
        if kwargs.get("session"):
            session = kwargs["session"]
            del kwargs["session"]
        else:
            session = self.session

        if kwargs.get("method"): kwargs["method"] = kwargs["method"].upper()
        return session.execute_request(**kwargs)
