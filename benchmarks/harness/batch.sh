#!/usr/bin/env bash
# Run one repetition of the whole benchmark, interleaved across arms (DESIGN.md section 6), grade each run,
# and write the report. Usage: [TASKS="T8 T9"] benchmarks/harness/batch.sh <version> <index> <plugin-dir> [budget]
set -u
version="$1"; index="$2"; plugin="$3"; budget="${4:-15}"; tasks="${TASKS:-T1 T2 T3 T4 T5 T6 T7}"
cd "$(dirname "$0")/../.."
for task in $tasks; do
  for profile in attentive rubber; do
    for arm in A B C; do
      id="$task-$arm-$profile-$index"
      if [ -f "benchmarks/results/$version/$id/grade.json" ]; then continue; fi
      echo "=== $id $(date +%H:%M:%S)"
      python benchmarks/harness/run.py --task "benchmarks/tasks/$task" --arm "$arm" --profile "$profile" \
        --index "$index" --version "$version" --budget "$budget" --plugin-dir "$plugin" 2>&1 | tail -1
      python benchmarks/harness/grade.py "benchmarks/results/$version/$id" 2>&1 | tail -1
    done
  done
done
python benchmarks/harness/report.py "benchmarks/results/$version" > "benchmarks/results/$version/REPORT.md" 2>&1
echo "=== done $(date +%H:%M:%S)"
