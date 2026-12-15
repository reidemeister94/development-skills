from src.http_client import Client


def run(client: Client, confirmations: list[dict]) -> None:
    for confirmation in confirmations:
        client.post("/confirmations", confirmation)
