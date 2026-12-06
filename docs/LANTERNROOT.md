# Lanternroot Hollow

An original, small cooperative Roblox world: cultivate Glowroot, explore the
root paths for a beacon fragment, shelter from nocturnal Wisps, and restore the
camp beacon. All progress is **session-only**: there is no DataStore persistence,
no purchases, and no promise that inventory survives leaving or a server restart.

## Deployment evidence

On December 6, 2026 the full-place artifact was published as revision **5** to
place `87572859567710`, universe `10781843820`. Universe visibility remained
**PRIVATE**. Exact version download matched the local artifact SHA-256
`3310e9ef3356a7cad3b95c21331286b1765a26a55ed03008d9da650cc0e955d2`.
The former revision was retained in protected local backup storage.

31 Python build/deployment tests, a server-source mocked-runtime harness, and
50 client HUD behavior assertions passed. These do not establish engine physics
or rendering acceptance. A real cloud Luau validation request was attempted and
returned HTTP 403 (scope not authorized); no engine playtest is claimed.

[Open the private place while signed into its owner account](https://www.roblox.com/games/87572859567710/).
The experience may still display its original Dashboard name, `first try`.

## Inspiration and originality

The design brief supplied these approximate concurrent-player snapshots for
**December 6, 2026** (not independently refreshed by these offline build tools):

- **Grow a Garden** — approximately **22,550**: approachable planting and harvesting.
- **99 Nights in the Forest** — approximately **166,169**: a readable day/night
  rhythm and a cooperative refuge.
- **Evade** — approximately **31,633**: spatial awareness and movement under pressure.

These are inspirations, not copied maps, scripts, characters, branding, or assets.
Lanternroot Hollow uses original Luau and procedurally arranged Roblox primitives,
Terrain/Lighting, and native UI rather than imported marketplace assets, external
images, music, meshes, or remotely downloaded code. The checker rejects external
asset references and known dynamic/network code patterns. It is a conservative
static gate, **not a security proof or Luau sandbox**; source review still matters.

## Full-place source and artifact

`world.project.json` is a separate **DataModel** project. The existing
`default.project.json`, model build, and preservation-only `scripts/deploy.py`
remain unchanged and are not a full-world deployment path.

The world project maps:

- `Workspace` with `Terrain`, plus the `Lighting` service.
- `ReplicatedStorage.LanternrootShared` → `src/world/shared`.
- `ServerScriptService.LanternrootServer` → `src/world/server`.
- `StarterPlayer.StarterPlayerScripts.LanternrootClient` → `src/world/client`.

`Main.server.luau` constructs the playable world and spawn at runtime;
`Main.client.luau` supplies the player UI. An empty-looking edit-mode Workspace
is therefore expected: a saved place does not need prebuilt map geometry or a
serialized SpawnLocation to pass this project's checks. Build-only `.validation`,
`node_modules`, and `__pycache__` directories are explicitly excluded from Rojo
and the source manifest; do not place runtime modules there.

From the repository root, with the checked-in/local Rojo **7.5.1** tool available:

```sh
.tools/rojo build world.project.json --output build/LanternrootHollow.rbxlx
PYTHONDONTWRITEBYTECODE=1 python3 scripts/check_world.py build/LanternrootHollow.rbxlx
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

The explicit default artifact is `build/LanternrootHollow.rbxlx`, **not**
`build/RobloxWorlds.rbxmx`. The XML checker requires the full-place services,
nonempty sources, the expected server/client entrypoints, and exact equality
between every serialized script and its corresponding current source file.
Missing, extra, changed, and duplicate scripts fail validation. It rejects
model-only projects, malformed/entity-bearing XML, known unsafe source patterns,
untrusted `require` expressions, and external Content URLs. Local hierarchy
module imports are allowed. Rebuild after any source change.

The unit suite includes positive/negative XML fixtures and fake-backed deployment
races, disk failure, confirmation gates, and uncertain upload tests. It also builds
and checks the actual world with Rojo when the runtime source files are present;
otherwise that particular test explicitly skips rather than claiming success.

## Private deployment: deliberate replacement, backup first

Implementation is prepared for the first authorized original private experience:

- Universe: `10781843820`.
- Root place: `87572859567710`.
- Expected owner: `3887472013`.
- Required visibility: **PRIVATE**, before and after upload.

The target file is authoritative. All three replacement confirmations are
required; publishing has its own additional confirmation. **Saving and publishing
are different operations.** `Saved` is the default and does not publish the
revision for joining players. `Published` makes a revision playable subject to
Roblox access controls; it does **not** change this universe to public.

For the reviewing operator only; these commands were **not executed against the
Roblox API** during implementation. Supply `ROBLOX_KEY` through a protected local
environment, never chat, source control, CLI arguments, or logs:

```sh
python3 scripts/deploy_world.py \
  --artifact build/LanternrootHollow.rbxlx \
  --confirm-replace \
  --confirm-universe 10781843820 \
  --confirm-place 87572859567710 \
  --version-type Saved
```

To explicitly publish the private revision, use the same arguments with
`--version-type Published --confirm-published`. Do not confuse a successful Saved
operation with a published world, or private publishing with public launch.

Deployment order:

1. Validate confirmations and the exact built XML/source before any API request.
2. Verify private visibility, expected owner, universe root place, and place identity.
3. Read the **latest current asset revision**, which may be newer than its published
   version; download that exact revision using the existing bounded, gzip-aware,
   trusted-origin downloader. API credentials are never sent to a CDN.
4. Preserve its exact uncompressed place bytes and SHA-256 metadata locally under
   **`/opt/data/roblox-backups`** by default (`--backup-dir` overrides explicitly).
   Files are exclusive-create, mode 0600, flushed and fsynced. This is a local
   backup, not a GitHub artifact; maintain separate protected copies as needed.
5. Re-download/check that pinned content, recheck the latest revision, and recheck
   private visibility and ownership. Refuse if anything changed or preservation fails.
6. Record intent, then issue **one PATCH attempt** with the new full-place bytes.
   This intentionally replaces the old world; unlike `deploy.py`, it does not
   upload the preserved bytes. Roblox does not provide an atomic compare-and-swap
   in this workflow: an unavoidable small race remains after the final checks.
   Keep concurrent Studio saves/publishes and other deployers stopped.
7. Record the operation and its completed result privately, validate the reported
   revision/publication state, and verify target privacy/identity again.

All transport and durable byte writes reuse `scripts/deploy.py` helpers; that
file's preservation-only entrypoint is retained unchanged. The new script never
calls it as a substitute for full-artifact upload. JSON intent, operation and
result records use its same durable exclusive writer; no API credentials or CDN
signed URLs are included in these records.

**Never automatically retry an uncertain PATCH**, a malformed response, polling
failure, or timeout. Inspect Creator Dashboard and private intent/operation/result
records first. The API may have accepted the mutation even if a response or local
record write failed. Polling is read-only and bounded; it never resubmits an upload.
Backups are not automatically restored: rollback is a separately reviewed,
authorized operation using the exact preserved place bytes and target metadata.
No visibility-changing API is called.

## Evidence boundary and engine acceptance

A successful Rojo build, XML/source validation, and passing offline/fake-backed
tests establish artifact structure and deployment control flow. They **do not**
establish engine behavior, successful cloud deployment, multiplayer playability,
or publication. **Not runtime-tested** unless separate Roblox Studio/engine
execution evidence is recorded. No Roblox API was called by this implementation
work, and no save/publish is implied by these instructions.

Before calling the world playable, a reviewer should open the built place in
Studio, run Play and a multi-client server test, inspect Output for errors, and
verify: runtime spawn/collision, harvest and seed loop, complete night survival,
Wisp refuge/chase rules, fragment traversal/checkpoints, server-authoritative
objectives, beacon win/reset, touch/keyboard UI, respawn behavior, late joining,
and the documented session-only reset. Confirm access remains private after any
explicitly authorized cloud save or publish.
