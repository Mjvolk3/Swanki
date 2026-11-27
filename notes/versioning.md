---
id: a25b1nv7s477g0gn1mdztac
title: Versioning
desc: ''
updated: 1795823275003
created: 1795823275003
---

## 2026.11.27 - Releases are deliberate, and reach PyPI again

GitHub tags had reached `v2.29.1` (2026.06.06) while PyPI still showed `2.0.0`, and the 79 commits on main after `v2.29.1` produced no release at all. Two causes, the same two torchcell had (its `notes/versioning.md`, 2026.09.29 and 2026.09.30):

- `commit_parser = "scipy"` accepts only `TAG: subject`. The repo writes `feat(scope): subject`, which that parser cannot read, so every push ended green with nothing released.
- `upload_to_pypi = "true"` is a python-semantic-release v7 option that later versions ignore. Nothing built a distribution and nothing uploaded one.

What changed, following torchcell:

- The parser is `conventional`, with an explicit `allowed_tags` list holding both spellings found in the history.
- A bump is a deliberate act. `REL` cuts a minor release, `PATCH` a patch release, and `!` after the type or a `BREAKING CHANGE:` paragraph a major. Everything else, `feat` and `fix` included, parses with no bump, so main stays "latest" between releases.
- `build_command` builds the wheel and sdist inside the release step. The workflow then attaches `dist/*` to the GitHub release and publishes to PyPI by trusted publishing from the `pypi` environment, so no PyPI token is stored. Both publish steps run only when `released == 'true'`. The action is pinned to `v10.7.0`.
- `gh workflow run semantic-release.yaml -f tag=vX.Y.Z` (job `publish-tag`) builds an existing tag and publishes it without bumping. A failed PyPI step cannot be retried by re-running the release job, because on a re-run nothing is new and the publish steps are skipped.

One step is outside the repository: the trusted publisher has to be registered once on pypi.org (project `swanki`, owner `Mjvolk3`, repository `Swanki`, workflow `semantic-release.yaml`, environment `pypi`). Until then a `REL` push still tags and creates the GitHub release, and only the PyPI step fails; `publish-tag` finishes it afterwards.

Every release produces two runs of the workflow. The first, on the `REL` commit, bumps and publishes. The second, on the bot's own bump commit, finds nothing to release and ends green. Check `https://pypi.org/pypi/swanki/<version>/json`, not the colour of the second run.

To cut a release: `git commit --allow-empty -m "REL: <what this release is>"` on main and push.
