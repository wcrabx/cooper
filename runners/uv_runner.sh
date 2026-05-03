#!/bin/bash
# Cooper UV runner — expects UV_PROJECT_ENVIRONMENT and APP_NAME in env
exec uv run --no-sync "$APP_NAME" "$@"
