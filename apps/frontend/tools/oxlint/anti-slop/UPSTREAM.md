# Vendored anti-slop Oxlint plugin

Source repository/commit: **unknown**. This copy was installed via the
`install-anti-slop` agent skill (`~/.agents/skills/install-anti-slop`), which
bundles the plugin as skill assets rather than pointing at a live upstream
checkout, and no recoverable commit hash or immutable snapshot identity ships
with those assets. Record the resolved revision here once one becomes
available from the skill or its upstream source.

Installed plugin paths:

- `tools/oxlint/anti-slop/index.ts` — generic plugin entry point, registered
  in `.oxlintrc.json` via `jsPlugins` as `anti-slop`.
- `tools/oxlint/anti-slop/rules/` — individual rule implementations.
- `tools/oxlint/anti-slop/shared/` — shared AST/type helpers used by the rules.
- `tools/oxlint/anti-slop/vendor/eslint-stylistic/` — vendored
  `padding-line-between-statements` logic backing `require-readable-spacing`.
  See its own `UPSTREAM.md` and `LICENSE` (MIT, ESLint Stylistic /
  OpenJS Foundation) for that rule's specific provenance.
- `tools/oxlint/anti-slop/effect/` — copied but **not registered**; this repo
  has no `effect` dependency, so the opt-in Effect plugin was left disabled
  per the skill's install procedure.

Dependencies installed:

- `@oxlint/plugins@1.73.0` (devDependency), pinned exactly to match the
  repository's existing `oxlint@~1.73.0`.

Configuration changes: `.oxlintrc.json` gained `ignorePatterns` (agent-tooling
directories plus `tools/oxlint/anti-slop/**`), `jsPlugins` registering
`anti-slop`, and all 18 generic anti-slop rules plus the native
`oxc/no-accumulating-spread` companion rule set to `"error"`.

Verification: `npm run lint` (oxlint + eslint) and `npm run build`
(type-check + vite build) both pass cleanly against current `src/`; no
findings in owned application source, so no cleanup was needed.

## Updating

Follow `references/update.md` in the `install-anti-slop` skill. Because the
base revision here is unknown, an update must use the "no base: conservative
port" path — diff incoming against this local copy directly rather than
assuming a three-way merge.
