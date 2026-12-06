#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
python3 -m claimmate_e evaluate --output evaluation/latest

