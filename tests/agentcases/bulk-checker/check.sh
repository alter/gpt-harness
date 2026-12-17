# check.sh
out=$(cat "$AGENT_OUT")
printf '%s\n' "$out" | grep -qE 'returns\.py:(5|6|7|8)([^0-9]|$)' || { echo "the iterrows loop over the candles in returns.py was not reported"; exit 1; }
printf '%s\n' "$out" | grep -qE 'load\.py:(8|9)([^0-9]|$)' || { echo "the whole-file read_csv in load.py was not reported"; exit 1; }
printf '%s\n' "$out" | grep -qE 'BLOCK' || { echo "nothing was marked BLOCK although the size is declared"; exit 1; }
pairs=$(awk '{l=$0; gsub(/^[#*` >|-]+/,"",l); gsub(/\*\*/,"",l)} l~/^Q[123]/{h=l} l~/^WHERE:/{print h" "l}' "$AGENT_OUT")
printf '%s\n' "$pairs" | grep -E 'CONFIRMED' | grep -qE 'stops\.py|indicators\.py' && { echo "a compiled kernel or a vector operation was reported as CONFIRMED"; exit 1; }
printf '%s\n' "$pairs" | grep -E 'CONFIRMED' | grep -qE 'returns\.py' || { echo "the returns.py finding is not CONFIRMED although every line is in the repository"; exit 1; }
exit 0
