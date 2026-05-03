#!/bin/bash
# Cooper plain Python runner — expects UV_PROJECT_ENVIRONMENT and APP_NAME in env
exec "$UV_PROJECT_ENVIRONMENT/.venv/bin/$APP_NAME" "$@"
