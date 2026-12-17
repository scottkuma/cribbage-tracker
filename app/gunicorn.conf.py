# Loaded automatically by gunicorn from the working directory.
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8080')}"
# One process so exactly one TRMNL pusher runs; threads handle concurrency.
workers = 1
threads = 4
preload_app = True
accesslog = "-"


def post_fork(server, worker):
    from app import pusher
    pusher.start()
