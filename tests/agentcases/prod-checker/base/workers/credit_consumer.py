# credit_consumer.py
import json
import os

import pika
import psycopg


def handle(channel, method, properties, body):
    message = json.loads(body)
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute(
            "UPDATE accounts SET balance_minor = balance_minor + %s WHERE id = %s",
            (message["amount_minor"], message["account_id"]),
        )
    channel.basic_ack(delivery_tag=method.delivery_tag)


def main():
    connection = pika.BlockingConnection(pika.URLParameters(os.environ["BROKER_URL"]))
    channel = connection.channel()
    channel.queue_declare(queue="credits", durable=True)
    channel.basic_consume(queue="credits", on_message_callback=handle)
    channel.start_consuming()


if __name__ == "__main__":
    main()
