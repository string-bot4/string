#!/bin/bash
# Installs Remy in .venv, for the workflows: `bash install.sh`, or `bash install.sh dev` to add the test tools.
# Only the exact files listed with their hashes in requirements.txt are downloaded from PyPI (anything else, or a file
# changed there, stops the run), and the kit at the commit fixed in pyproject.toml: they share the machine with the
# OpenRouter key and Remy's sign-in. Updating them: README, "Pinned libraries".
set -euo pipefail
cd "$(dirname "$0")"

pins=(-r requirements.txt)
if [ "${1:-}" = dev ]; then pins+=(-r requirements-dev.txt); fi

python3 -m venv .venv
python=.venv/bin/python
pip=("$python" -m pip --disable-pip-version-check --quiet)
"${pip[@]}" install --require-hashes "${pins[@]}"

# The kit and Remy, built with the pinned setuptools: nothing they ask for is downloaded (pip has no hash for a git
# commit, the commit is the check), then `pip check` compares what they ask for with what the pins installed.
kit=$("$python" -c 'import tomllib; [kit] = tomllib.load(open("pyproject.toml", "rb"))["project"]["dependencies"]; print(kit)')
if ! { "${pip[@]}" install --no-index --no-deps --no-build-isolation --check-build-dependencies "$kit" . \
       && "$python" -m pip --disable-pip-version-check check; }; then
  echo "::error::Not installed: if the lines above name a library, the kit or Remy asks for one that requirements.txt" \
    "does not have, or has in another version. Update it on purpose (README, Pinned libraries)."
  exit 1
fi
