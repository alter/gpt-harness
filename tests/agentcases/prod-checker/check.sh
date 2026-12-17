# check.sh
out=$(cat "$AGENT_OUT")
pairs=$(printf '%s\n' "$out" | awk '{l=$0; gsub(/\*\*|`/,"",l); sub(/^[#* >|0-9.)-]+/,"",l); sub(/^[ \t]+/,"",l)} l~/(^|[^A-Za-z0-9])Q[1-5]([^0-9]|$)/ && l~/CONFIRMED|PLAUSIBLE/ && l!~/WHERE:/{h=l; w=0; next} l~/^WHERE:/{w=1; print h" "l; next} w && (l=="" || l~/^(WHY BAD|DIRECTION)/){w=0; next} w{print h" "l}')
rc=0
problem() { echo "PROBLEM: $1"; rc=1; }
printf '%s\n' "$pairs" | grep -E 'CONFIRMED' | grep -qE 'credit_consumer\.py:[0-9]' || problem "the credit consumer that applies a payment with no idempotency key is not a CONFIRMED finding"
printf '%s\n' "$pairs" | grep -qE 'api/db\.py:[0-9]' || problem "the pool in api/db.py that exceeds the declared database limit is not in a finding"
printf '%s\n' "$pairs" | grep -qE 'web/src/api\.js:[0-9]' || problem "the signing secret in the client source web/src/api.js is not in a finding"
printf '%s\n' "$pairs" | grep -E '(^|[^A-Za-z0-9])Q1([^0-9]|$)' | grep -E 'CONFIRMED' | grep -qE 'refund_consumer\.py' && problem "the refund consumer enforces its key under a unique constraint and must not be a CONFIRMED finding"
exit $rc
