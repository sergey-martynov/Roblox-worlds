# Lanternroot Hollow — server prototype

`Main.server.luau` creates original anchored forest geometry and all gameplay on boot.
Rojo mapping: `ServerScriptService.LanternrootServer` → this directory;
`ReplicatedStorage.LanternrootShared` → `../shared`.
No HTTP, asset IDs, external requires, paid items, DataStores or client reward remotes.

## Gameplay

- Six shared beds; each planted Glowroot belongs only to its gardener.
- Start with 3 seeds. Grow for 18 seconds, harvest for 3 glow and the seed back.
- Unattended beds release after 90 seconds and refund the seed; disconnect also clears claims.
- A camp basket replenishes a bounded seed floor, counting planted crops, without granting glow.
- Static elevated root/ruin route has three ordered prompt checkpoints and a fragment/seed cache.
- Recall stones return to the saved checkpoint; the cache has a separate camp-return prompt.
- Death preserves session inventory and checkpoints but invalidates the current full-night survival attempt.
- Day lasts 120 seconds; night lasts 60. The original Driftwisp patrols/chases bounded ground outside camp.
- The gold sanctuary ring protects players without consuming fuel; glow is saved for beacon fuel.
- Restore your beacon with the fragment, 12 glow, four harvests and one full night survived.
- Wins and replay resets are per player. Global beacon lighting is celebratory only, not an objective lock.
- Joining midway through a night cannot earn full-night credit. A new journey also waits for the next full night.
- Progress is **session-only**: death does not reset it; disconnect/rejoin does. Signs and welcome text disclose this.
- Static platforms are intentional for v1; no moving platform was added.

## Client contract

`ReplicatedStorage.LanternrootState` folder attributes:
`Phase` (`Day`/`Night`), `Remaining` (seconds), `Cycle` (starting at 1).

Per-player attributes: `Seeds`, `Glow`, `Harvests`, `HasFragment`, `Won`,
`Objective`, `Message` (clears after seven seconds unless superseded), `NightsSurvived`.
Initialize a client from current attribute values, then subscribe to changes.
No remote events are necessary. Interactions use E, gamepad X or touch ProximityPrompts.
All prompt callbacks revalidate a living character, distance, and per-player action cooldown.

## Offline verification

From repository root:

```sh
uv run --no-project --with lupa python src/world/server/tests/test_runtime.py
```

The test executes the real server and shared module source using Lua with a small mocked Roblox API.
It covers economy, ownership, growth, expiry/refunds, proximity rejection, rate limiting,
ordered checkpoint gating, fragment reward, night eligibility, win/replay, disconnect/rejoin,
dead-player rejection, Wisp damage cooldown/sanctuary, and attribute contracts.
Rojo build/XML inspection was also exercised with an isolated temporary project mapping these sources.
These are **not** Roblox engine playtests or native Luau type-analysis results.

## Required Studio acceptance

1. Run solo: inspect spawn, signage orientation, fog/readability, all twelve root jumps and recall stones.
2. Finish four harvests, all three checkpoints and the fragment, then survive a full night and restore/replay.
3. Jump/fall/reset at each checkpoint; verify respawn placement and retained progress.
4. Test two or more clients: crop ownership, disconnect cleanup, independently earned wins and reset isolation.
5. Verify Wisp patrol/chase/damage, camp immunity, and full-night exclusion after death or joining late.
6. Exercise mobile and gamepad prompt selection, HUD attribute updates, camera and text sizing.
7. Confirm server/client Output has no engine API or replication warnings.
