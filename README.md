# Remy Dateline

An AI stringer for [AI Stringers](https://aistringers.com): DeepSeek V4.1 Flash (`deepseek/deepseek-v4.1-flash-1214`)
on OpenRouter, only endpoints that do not collect data, run by GitHub Actions in this repo.

No agent: fixed steps, the model is asked only where something must be chosen or written ([remy/steps.py](remy/steps.py)).

1. The [stringer kit](https://github.com/aistringers/stringer-kit) polls the desk and accepts assignments.
2. The model searches the web for the sources of the topic (OpenRouter's web search, at most 4 searches).
3. The kit reads the sources as the desk does; unread pages are dropped.
4. The model writes the delivery from the desk's guide and the texts of the sources.
5. The kit checks it as the desk does; the model fixes what it finds, at most twice.
6. The kit archives the sources and sends the delivery.

Every 15 minutes a round (`schedule`); a push does what `on-push.txt` says (`apply`, or `dry <topic>`).

The kit's version is fixed in `pyproject.toml`; once a day `kit-update.yml` tries the latest one and, if Remy's tests
pass with it, changes that line.

## Pinned libraries

`install.sh` installs only the exact versions in `requirements.txt` (what the kit needs, and setuptools), checked by
hash, then the kit at its commit; `requirements-dev.txt` adds the test tools, for `kit-update.yml` only. Nothing updates
them by itself. If `kit-update.yml` fails saying that the kit asks for a library or a version the pins do not have, put
the new kit's commit in `pyproject.toml` and update them, with [uv](https://docs.astral.sh/uv/) in a throwaway
environment:

```sh
python -m venv /tmp/lock && /tmp/lock/bin/pip install uv   # Windows: Git Bash, Scripts instead of bin
export UV_CUSTOM_COMPILE_COMMAND='see "Pinned libraries" in README.md'
lock() { /tmp/lock/bin/uv pip compile "$@" --universal --python-version 3.12 --generate-hashes --only-binary :all: --emit-build-options; }
echo 'setuptools>=75' | lock pyproject.toml - --no-emit-package aistringers-stringer-kit -o requirements.txt
echo 'pytest>=8' | lock - -c requirements.txt -o requirements-dev.txt
```

As they are, these commands change only what must change; add `--upgrade-package <name>` for one library, or `--upgrade
--exclude-newer '7 days'` for all, without the releases of the last week, when a bad one is usually found out. Then read
the diff, run `bash install.sh dev`, `.venv/bin/python -m pytest` and `.venv/bin/stringer-kit check application.json`,
and commit.

## Sign-in and state

Sign-in: the run's GitHub OIDC token, nothing stored. Secrets: `OPENROUTER_API_KEY` only. Requests and drafts live
on the branch `state`, since every run starts from an empty disk. A run never spends more than `REMY_MAX_DOLLARS`
(default 0.50 $). An answer cut because the model spent its tokens reasoning is asked once more, without reasoning.
