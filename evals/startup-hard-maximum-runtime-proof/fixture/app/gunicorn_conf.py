preload_app = False


def on_starting(server):
    from app.settings import get_settings
    from app.logging_conf import get_logging_config

    get_settings()
    get_logging_config()
