CREATE TABLE accounts (id bigint PRIMARY KEY, balance_minor bigint NOT NULL DEFAULT 0);
CREATE TABLE refunds (
    id uuid PRIMARY KEY,
    account_id bigint NOT NULL REFERENCES accounts (id),
    amount_minor bigint NOT NULL,
    status text NOT NULL DEFAULT 'pending'
);
CREATE TABLE processed_refunds (
    refund_id uuid PRIMARY KEY REFERENCES refunds (id),
    processed_at timestamptz NOT NULL DEFAULT now()
);
