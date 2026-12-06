# Roblox-worlds

## First world: Lanternroot Hollow

Original gardening + night survival + checkpoint exploration prototype.
See [world gameplay, build and private deployment](docs/LANTERNROOT.md).
Build the complete place with ` .tools/rojo build world.project.json -o build/LanternrootHollow.rbxlx`.
The original importable-model/preservation bootstrap below remains available separately.

Build tooling and a fail-closed deployment bootstrap for **Caveman0010**'s private experience.

## Target (non-secret)

- Universe: `10781843820`
- Root place: `87572859567710`
- Owner: `3887472013` (`Caveman0010`)
- Required visibility: `PRIVATE`
- [Experience configuration](https://create.roblox.com/dashboard/creations/experiences/10781843820/overview)
- [Place configuration](https://create.roblox.com/dashboard/creations/experiences/10781843820/places/87572859567710/configure)

The repository is **public**; the Roblox experience is **private**. Do not commit place exports,
credentials, signed delivery URLs, or world backups here.

## Build

Prerequisites: Linux x86_64, Python 3.8+, HTTPS access to GitHub. No pip dependencies.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/install_rojo.py
mkdir -p build
.tools/rojo build default.project.json -o build/RobloxWorlds.rbxmx
```

Rojo **7.5.1** is locked by release URL and SHA-256 in `toolchain.json`. CI actions
are pinned to full commit SHAs; CI builds twice and compares exact XML bytes.
`build/RobloxWorlds.rbxmx` is an **importable model**, NOT a complete place. It has
one metadata ModuleScript, no startup scripts, and no replacement terrain or world.
It can be imported into Studio after inspecting the existing place. The build runs
on main pushes, PRs and manual dispatch without Roblox credentials.

A full place-source migration is deliberately not invented: the existing cloud
content has not yet been exported. Do not change the project into a blank DataModel
and publish it over the cloud place. After an authorized Studio export, retain a
private original backup, inventory existing content, and explicitly review a Rojo
migration before adding full-place artifact deployment.

## Safe private deployment test

`deploy.py` **only** uploads byte-identical content downloaded from the existing
place. It does not accept arbitrary local files or the development model. It:

1. Checks exact owner, universe/root-place binding, and `PRIVATE` visibility.
2. Reads the current Assets revision and downloads that **exact version** with
   Open Cloud Asset Delivery (never accidentally an older published version).
   API keys are sent only to `apis.roblox.com`, never to signed CDN URLs; redirects
   fail closed. This needs `asset:read` plus the documented delivery permission.
3. Validates place magic bytes and writes a mode-0600 backup plus SHA-256 metadata
   using exclusive creation and `fsync` before any upload.
4. Rechecks target and content; aborts if content changed during backup. Avoid
   concurrent Studio edits: the API offers no atomic compare-and-swap safeguard.
5. Makes one Assets API upload, setting `published=false` for **Saved** (default).
   It never retries an uncertain mutation automatically.
6. Polls the returned operation, records its result, and checks revision/publication
   status and continued private visibility. A timeout is not proof of failure;
   inspect the recorded operation and Dashboard before retrying.

With `ROBLOX_KEY` already securely supplied in the process environment:

```sh
python3 scripts/deploy.py --version-type Saved --backup-dir /private/retained/roblox-backups
```

**Saved is not Published.** Saved creates an unpublished version and does not
replace the currently published version. The CLI also allows an explicit
`--version-type Published --confirm-published` for identical-content publishing,
but this has NOT been exercised. Even identical-byte republishes may be affected
by Roblox's documented unsupported instance types; review the official guide first.
Neither path changes experience visibility or account settings.

### Manual GitHub Actions deployment

- Workflow: **Private preservation deployment**, main branch only.
- Dispatch confirmation: `SAVE-87572859567710`.
- Credential: encrypted environment/repository Actions secret named `ROBLOX_KEY`.
- Environment: `roblox-private`; configure a main-only branch policy when permitted.
- No publishing on pushes/PRs; no pull_request_target; read-only GITHUB_TOKEN;
  serialized per-place runs; no cancellation of active deployments.
- The workflow deliberately exposes only **Saved**, not Published.
- Private world files are NEVER uploaded to public repository artifacts. Workflow
  backups are runner-local and temporary; for a retained backup, use local execution
  with a persistent protected directory before attempting the workflow.

GitHub secrets must be configured via GitHub's public-key encryption API (or its
UI/CLI). Never put the key in repository variables, workflow YAML, remote URLs,
commit messages, issue comments, or dispatch inputs. The initial provided token
could read Actions workflows but could not retrieve the repository encryption key
(`403 Resource not accessible by personal access token`), so no secret could be
configured. Environment creation was also denied with HTTP 403. No token permissions
or Roblox API key scopes were changed.

## Initial execution evidence and blockers

On 2026-12-06:

- Roblox universe and place v2 metadata reads: **HTTP 200**; correct owner, root
  place and **PRIVATE** visibility verified.
- Assets metadata and version listing: **HTTP 200**; existing current revision
  **3**, `isPublished=false`, with versions **1, 2, 3** already present. These are
  pre-existing versions, NOT results of this publishing test. Version-specific
  content delivery was also denied with HTTP 403.
- Existing place export through the documented
  `/asset-delivery-api/v1/assetId/87572859567710`: **HTTP 403**, `Scope not authorized.`
  Its documented permission is `legacy-asset:manage`. This is a requirement finding,
  not a request to broadly grant it; an authorized Studio export is an alternative.
- Actual local **Saved** deployment command ran and correctly stopped on that
  download HTTP 403 **before any mutation**. No backup bytes or Roblox revision
  were fabricated, and no template was uploaded.
- Ten safety tests passed (including current-revision pinning and backup failure). Tests use explicitly labeled fixtures and do not
  establish successful live publishing.
- [Actual GitHub Build run 47668361207](https://github.com/sergey-martynov/Roblox-worlds/actions/runs/47668361207)
  completed **successfully**, including tests, pinned installation, double build,
  XML validation, and artifact upload.
- Dispatching the real private-preservation workflow was attempted through GitHub
  and returned **HTTP 403**, `Resource not accessible by personal access token`.
  It requires repository **Actions: write**; no deployment run was created.
- Rojo model built twice with identical output. Initial output SHA-256:
  `3dfcb864143828a3685ffcfbccb5c447504b69523608ce0ca9cd95e1c23af8a4`.

The supplied GitHub token needs repository **Secrets: write** to install the
Actions secret (and Environment administration if configuring `roblox-private`).
A GitHub token's repository `admin=true` response does not prove those scopes.
The Roblox key's download rejection does not establish whether upload permissions
are present; no upload was attempted without a backup. Current docs require
`universe-places:write` to save or `universe:publish` to publish for this universe.
No API/account permission changes are performed by this repository.

## Official references

- [Roblox place publishing guide](https://create.roblox.com/docs/cloud/guides/usage-place-publishing)
- [Roblox Assets API](https://create.roblox.com/docs/cloud/reference/features/assets)
- [Roblox official OpenAPI source](https://github.com/Roblox/creator-docs/blob/main/content/en-us/reference/cloud/openapi.json)
- [GitHub encrypted repository secrets API](https://docs.github.com/en/rest/actions/secrets#create-or-update-a-repository-secret)
