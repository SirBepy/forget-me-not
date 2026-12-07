#!/bin/sh
# Ships the current commit to production.
set -e
release-push "$@"
