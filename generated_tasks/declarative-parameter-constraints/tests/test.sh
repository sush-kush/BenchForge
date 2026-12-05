#!/bin/sh

set -u

mkdir -p /logs/verifier
export PYTHONPATH=/app/click/src

pytest --ctrf /logs/verifier/feature-ctrf.json /tests/test_constraints.py -rA
feature_status=$?

pytest --ctrf /logs/verifier/regression-ctrf.json /app/click/tests -q
regression_status=$?

printf '%s\n' "$feature_status" > /logs/verifier/feature-status.txt
printf '%s\n' "$regression_status" > /logs/verifier/regression-status.txt

if [ "$feature_status" -eq 0 ] && [ "$regression_status" -eq 0 ]; then
    printf '1\n' > /logs/verifier/reward.txt
else
    printf '0\n' > /logs/verifier/reward.txt
fi
