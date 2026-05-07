#!/bin/bash
set -e

# 以root身份修正缓存目录权限（volume挂载后可能被root拥有）
if [ "$(id -u)" = "0" ]; then
    mkdir -p /home/appuser/.cache/huggingface /home/appuser/.cache/torch
    chown -R appuser:appuser /home/appuser/.cache
    exec gosu appuser "$@"
else
    mkdir -p /home/appuser/.cache/huggingface /home/appuser/.cache/torch 2>/dev/null || true
    exec "$@"
fi
