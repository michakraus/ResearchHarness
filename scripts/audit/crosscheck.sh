#!/usr/bin/env bash
# Two totals of transcripts.jl, computed again on a separate path: jq over the raw transcripts.
#
#   crosscheck.sh <from-iso> <to-iso>
#
# 1. All context tokens (input + cache write + cache read) of the Claude Code transcripts, every
#    API message counted once, records of a sub-agent inside a main file left out.
# 2. The cache reads of the julia-builder runs, found by their .meta.json.
#
# Compare with the sums over runs.tsv of input, cache_write_5m, cache_write_1h and cache_read:
# all source=claude rows for 1, the agent_type=julia-builder rows for 2.
set -euo pipefail
from=$1
to=$2
root=$HOME/.claude/projects
# Keep token counts and sums within jq's safe integer range.
max=9007199254740991
counts='^(0|[1-9][0-9]{0,15})'$'\t''(0|[1-9][0-9]{0,15})$'

# shellcheck disable=SC2016
usage='def count:
         if . == null then 0
         elif type == "number" and . >= 0 and . <= $max and floor == . then . + 0
         else error("invalid token count")
         end;
       [.[] | select(.type == "assistant" and .timestamp >= $from and .timestamp < $to
                     and .message.usage != null and .message.model != "<synthetic>"
                     and (($sub == "1") or (.isSidechain != true)))]
       | group_by(.message.id) | map(.[0].message.usage)
       | map((.cache_read_input_tokens | count) as $read
             | ((.input_tokens | count) + (.cache_creation_input_tokens | count) + $read), $read)
       | [([.[range(0; length; 2)]] | add | count), ([.[range(1; length; 2)]] | add | count)] | @tsv'

total=0
builder_read=0
failed=()
while IFS= read -r -d '' f; do
  sub=0
  [[ $f == */subagents/* ]] && sub=1
  if ! out=$(jq -rs --arg from "$from" --arg to "$to" --arg sub "$sub" --argjson max "$max" "$usage" "$f" 2>/dev/null) ||
     [[ ! $out =~ $counts ]]; then
    failed+=("$f")
    continue
  fi
  IFS=$'\t' read -r all read_ <<<"$out"
  # Builder cache reads are a subset of the context total.
  if (( all > max - total )); then
    failed+=("$f")
    continue
  fi
  total=$((total + all))
  if [[ $sub == 1 && -f ${f%.jsonl}.meta.json ]] && grep -q '"agentType":"julia-builder"' "${f%.jsonl}.meta.json"; then
    builder_read=$((builder_read + read_))
  fi
done < <(find "$root" -name '*.jsonl' -newermt "${from:0:10}" -print0)

echo "context tokens, all Claude Code runs: $total"
echo "cache reads, julia-builder runs: $builder_read"
echo "files jq could not parse: ${#failed[@]}"
if [ "${#failed[@]}" -gt 0 ]; then
  printf '  %s\n' "${failed[@]}"
fi
