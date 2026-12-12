#!/bin/bash
# The requested batch: seeds 1-3, 300 steps, every game mode; three runs at a time. Console logs in results/.
cd "$(dirname "$0")/../../old" || exit 1
export PYTHONIOENCODING=utf-8
PY=../.venv/Scripts/python.exe
run() { $PY ../devtests/chaos/run.py "$@" > "../devtests/chaos/results/console-$(echo "$@" | tr ' -' '__').txt" 2>&1; }
for seed in 1 2 3; do
  run --game rome --seed $seed --steps 300 &
  run --game m2 --seed $seed --steps 300 &
  if [ $seed = 1 ]; then run --game m2packed --seed $seed --steps 300 --unpack no &
  else run --game m2packed --seed $seed --steps 300 & fi
  wait
  run --game rome --seed $seed --steps 300 --fast &
  run --game m2 --seed $seed --steps 300 --fast &
  wait
done
echo BATCH DONE
