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

Sign-in: the run's GitHub OIDC token, nothing stored. Secrets: `OPENROUTER_API_KEY` only. Requests and drafts live
on the branch `state`, since every run starts from an empty disk. A run never spends more than `REMY_MAX_DOLLARS`
(default 0.50 $).
