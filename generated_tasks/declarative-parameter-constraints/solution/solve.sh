#!/bin/sh

set -eu

cd /app/click
git apply --unsafe-paths /solution/reference.patch
