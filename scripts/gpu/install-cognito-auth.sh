#!/usr/bin/env bash
set -euo pipefail

install -m 600 /dev/stdin /home/ubuntu/fynlop-auth.py
install -m 600 /dev/stdin /home/ubuntu/fynlop-auth.service
