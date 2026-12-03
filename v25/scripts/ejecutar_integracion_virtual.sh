#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=42
exec "${PYTHON:-python3}" -m carrito.tanda_integrada "$@"
