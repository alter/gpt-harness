# deposits.py
import json

import pika


def publish_credit(channel, account_id, amount_minor):
    body = json.dumps({"account_id": account_id, "amount_minor": amount_minor})
    channel.basic_publish(
        exchange="",
        routing_key="credits",
        body=body,
        properties=pika.BasicProperties(delivery_mode=2),
    )
