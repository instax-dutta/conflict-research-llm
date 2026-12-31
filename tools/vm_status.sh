#!/bin/bash
# Health probe for a remote GPU VM during the evaluation phase.
# Supply VM_SSH_KEY, VM_SSH_HOST, and optionally VM_SSH_USER / VM_PROXY_CMD.
set -u

KEY="${VM_SSH_KEY:-}"
HOST="${VM_SSH_HOST:-}"
USER_NAME="${VM_SSH_USER:-ubuntu}"
PROXY="${VM_PROXY_CMD:-}"

if [ -z "$KEY" ] || [ -z "$HOST" ]; then
  echo "Usage: VM_SSH_KEY=/path/to/key VM_SSH_HOST=host [VM_SSH_USER=user] [VM_PROXY_CMD='...'] $0"
  exit 1
fi

if [ ! -r "$KEY" ]; then
  echo "ERROR: SSH key missing or unreadable at $KEY"
  exit 1
fi

read -r -d '' CMD <<'EOF' || true
stty -echo
LOG=$(ls -t /tmp/eval2.log /tmp/eval.log 2>/dev/null | head -1)
echo "EVAL_LOG: $LOG"
echo "EVAL_PID: $(pgrep -f 'evaluate_adapter.py' | head -1)"
echo "CHAIN_PID: $(pgrep -f 'chain.sh' | head -1)"
echo "EVAL_PROGRESS: $(tr '\r' '\n' < $LOG 2>/dev/null | grep -oE '(base|sft) [0-9]+/3000' | tail -1)"
echo "EVAL_LAST: $(tr '\r' '\n' < $LOG 2>/dev/null | grep -E '^(base|sft) ' | tail -1)"
echo "EVAL_RESULT: $(test -f /workspace/output/eval.json && echo present || echo pending)"
echo "GPU: $(nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader)"
echo "EVAL_ERROR: $(grep -iE 'Traceback|RuntimeError|ValueError|OutOfMemory|EVAL_EXIT=[^0]' $LOG 2>/dev/null | tail -1)"
echo "ADAPTER_FILES: $(ls /workspace/output/adapters/conflict-corpus-4b 2>/dev/null | wc -l)"
exit
EOF

SSH_OPTS=(-tt -S none -o StrictHostKeyChecking=accept-new -o ConnectTimeout=25 -i "$KEY")
if [ -n "$PROXY" ]; then
  SSH_OPTS+=(-o "ProxyCommand=$PROXY")
fi

printf '%s\n' "$CMD" |
  ssh "${SSH_OPTS[@]}" "$USER_NAME@$HOST" 2>&1 |
  sed 's/\x1b\[[0-9;?]*[a-zA-Z]//g; s/\r//g' |
  grep -vE '^\s*$'
