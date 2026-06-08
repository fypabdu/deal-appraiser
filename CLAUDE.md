# CLAUDE.md

This repository is governed by [AGENTS.md](AGENTS.md). Read it in full before doing any work, then follow [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) one task at a time.

Key rules to keep in mind at all times:

- Test driven development. Run tests before and after every task. The suite must be green to call a task done.
- One task per commit. Suggest the commit message, wait for confirmation, then commit and push.
- Comprehensive structured logging with rich context in every part of the app.
- Configuration and secrets through environment variables only. Never commit `.env`.
- SOLID and clean code. Comments explain why, not what.
- No em dashes anywhere.
- Be frugal with tokens. Read only what the current task needs.
- The environment is WSL2 Ubuntu, managed with uv and the Makefile.
