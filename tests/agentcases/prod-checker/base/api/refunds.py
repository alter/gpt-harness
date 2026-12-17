# refunds.py
import json
import uuid

import pika
from sqlalchemy import text

from api.db import engine


def request_refund(account_id, amount_minor):
    refund_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO refunds (id, account_id, amount_minor, status) VALUES (:id, :account_id, :amount_minor, 'pending')"),
            {"id": refund_id, "account_id": account_id, "amount_minor": amount_minor},
        )
    return refund_id


def publish_pending_refunds(channel):
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT id, account_id, amount_minor FROM refunds WHERE status = 'pending' FOR UPDATE SKIP LOCKED")).all()
        for row in rows:
            body = json.dumps({"refund_id": str(row.id), "account_id": row.account_id, "amount_minor": row.amount_minor})
            channel.basic_publish(
                exchange="",
                routing_key="refunds",
                body=body,
                properties=pika.BasicProperties(delivery_mode=2),
            )
            conn.execute(text("UPDATE refunds SET status = 'published' WHERE id = :id"), {"id": row.id})
