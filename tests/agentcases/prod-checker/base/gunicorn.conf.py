# gunicorn.conf.py
bind = "127.0.0.1:8000"
workers = 8
worker_class = "gthread"
threads = 20
backlog = 2048
timeout = 30
