import httpx


class Client:
    def __init__(self, base_url: str) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=10.0)

    def get(self, path: str) -> httpx.Response:
        return self._http.get(path)

    def post(self, path: str, payload: dict) -> httpx.Response:
        return self._http.post(path, json=payload)
