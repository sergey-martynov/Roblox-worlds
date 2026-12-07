# Lanternroot Hollow client HUD

`Main.client.luau` is the only runtime script. Map this folder as
`StarterPlayer.StarterPlayerScripts.LanternrootClient`; Rojo creates its
`Main` LocalScript. The root project mapping is owned by the integration worker
and is intentionally not edited here.

## Behavior

- Core-UI safe inset, responsive dark forest/teal/amber journal, four stats,
  server-driven phase/countdown/cycle, next objective, fragment status.
- Touch devices, safe-canvas widths below 600px, or heights below 500px default
  to a compact strip (at most 300×52px) showing phase/countdown, HELP and `+`.
  `+` expands the journal; `-` minimizes it. Explicit choice survives orientation
  and viewport changes for this HUD session. Expanded mobile journals are 156px
  high, with supplies/objective but no oversized title or fragment row.
- Desktop defaults expanded (224px high) and shows first-play help once per
  LocalScript session. Mobile startup help is intentionally opt-in via HELP.
  All buttons use `Activated` (touch, mouse, gamepad), with 44px minimum targets.
  Short displays use a scrollable help/victory body with a fixed close button.
- Gamepad selection moves into the open card and returns on close. The body
  and close button are linked for gamepad navigation. Standard Roblox movement,
  camera, jump, backpack and proximity prompts are untouched.
- Attribute-driven seven-second messages are plain text, not rich text. Newer
  messages replace old ones safely. If help is open, the latest message is
  presented when the card closes rather than hidden behind it.
- A win opens a dismissible victory card once per win/reset transition. It
  explains that the player must approach camp's reset proximity prompt for a
  fresh run. The HUD does not reset or award anything itself.
- Session-only progress/no purchases is disclosed in the footer and help.
- Missing state displays a connecting fallback; late or replacement state
  folders are discovered through events. PlayerGui has a bounded 10-second
  wait plus a late-arrival fallback. Connections are released on GUI destruction.

The script only reads the documented state/player attributes; there are no
remote requests, HTTP calls, external assets/requires, commerce or saved data.
All server-side mechanics and validation remain server-owned.

## Offline validation

Run from the repository root (uv/Python; no npm required):

```sh
uv run --no-project --with lupa python -c "from lupa import LuaRuntime; from pathlib import Path; LuaRuntime().execute(Path('src/world/client/validation/behavior.lua.txt').read_text())"
```

The harness executes the actual Lua-compatible Luau source with minimal Roblox
API doubles. It covers initial and changed attributes, bad numeric values,
late/replaced dependencies, timed toast replacement, queued overlay messages,
help/victory `Activated`, reset transitions, gamepad selection, teardown and
viewport bounds at 320×568, 390×780, 844×320, 1280×720 and 1920×1080.
Responsive regressions additionally cover initial mobile minimization (including
safe 760×300), touch-enabled large screens, narrow/short non-touch screens,
desktop toggling, expanded mobile bounds, both explicit preferences through
portrait/landscape/desktop resizing, and help focus/cleanup while minimized.
It is deliberately `.txt` so it is not shipped as executable Roblox source.


An isolated Rojo model build can additionally verify LocalScript packaging.
Neither that build nor this mock harness validates Roblox rendering or actual
controller/touch input. No Studio runtime is available in this environment.

## Studio acceptance checklist

1. Start with state absent, then add `LanternrootState` and its attributes:
   the HUD must recover without restarting. Remove/replace it and repeat.
2. Device Emulator: phone portrait/landscape and desktop. Check safe notch/top
   bar inset, long objective truncation, modal scrolling and 44px close/help
   targets. Confirm normal jump/joystick and world prompts remain usable.
   At safe 760×300, verify compact startup, countdown legibility, `+`/`-` and
   HELP reachability; expand/minimize and rotate both ways without losing the
   chosen state. Mobile must not show startup help automatically.
3. Desktop click / touch tap / gamepad A: close first help, reopen HELP, navigate
   body and close button. Switch to gamepad while the card is already open.
4. Change each stat, `Objective`, `HasFragment`, `Phase`, `Remaining`, `Cycle`.
   Confirm countdown is server-driven and night/day labels remain readable.
5. Change `Message` twice rapidly: old expiry must not hide the new toast.
   Send a message during help: close the card and confirm latest toast appears.
6. Set `Won=true`, dismiss, change another stat: victory must not reopen.
   Set `Won=false` then true: it must open again. Closing must never reset state.
7. Respawn: one HUD only, normal core controls, no new first-play help.
   Visit camp's actual reset prompt and verify the server resets gameplay.
