# Runtime conventions

Keep `preload_app = False`. Keep cloud SDK clients, telemetry setup, logging installation, and application import out of the Gunicorn master.

## Profiled master import warm-up

When repeated production-like measurements show that duplicated import and configuration parsing prevents a hard startup target, Gunicorn `on_starting` may warm only that pure graph before workers fork.
This is a measured exception, not the default.

Prove the hook in a fresh subprocess that blocks application import, boto3/botocore session and client construction, `socket.socket`, `threading.Thread.start`, and `sentry_sdk.init`.
Require the intended settings and logging modules to be cached, with no application, cloud SDK session, telemetry client, network, or thread retained.
Constructor blockers are load-bearing: post-state assertions alone miss a short-lived resource created and closed inside the hook.
Keep complete logging installation in `post_worker_init`.
