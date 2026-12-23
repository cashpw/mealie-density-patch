# Mealie density patch

This repository builds a thin, density-aware frontend patch on top of stock Mealie images so the built-in unit switcher converts dry and semi-solid volume ingredients (such as `1/4 cup all purpose flour`) to metric grams (`30 g` at 1x, `90 g` at 3x) instead of milliliters (`60 ml`). It touches zero database tables, zero Alembic migrations, and zero backend Python files.

## Quick start

### Deploy via GitHub Container Registry

1. Push this repository to GitHub (for example, `github.com/cashpw/mealie-density-patch`)
2. Run the **Build density-patched Mealie image** workflow from the Actions tab (or push a change to `density-conversion.patch` or `Dockerfile.density`)
3. Point `~/containers/mealie/docker-compose.yml` on `ssh home` at the published image:

```yaml
services:
  mealie:
    # Stock rollback: image: ghcr.io/mealie-recipes/mealie:v3.32.0
    image: ghcr.io/cashpw/mealie:v3.32.0-density
```

4. Pull and restart Mealie:

```bash
ssh home 'cd ~/containers/mealie && docker compose pull mealie && docker compose up -d mealie'
```

### Build locally (fallback without GitHub Actions)

Run `./build-local.sh` to shallow-clone upstream Mealie, apply `density-conversion.patch`, run the Vitest unit suite, compile the Nuxt SPA, and build the Docker image.

```bash
# Build locally for default version (v3.32.0)
./build-local.sh

# Build for a specific Mealie tag and push the Docker build to ssh home
./build-local.sh v3.32.0 --deploy-home
```

## Seeding and auditing food densities

Density values live in [data/densities.csv](data/densities.csv) and are stored in Mealie's existing `ingredient_food_extras` table under the `density_g_per_ml` key. Liquids stay untagged so they continue converting volume-to-volume (`ml`/`L`).

```bash
# Preview matches and pending changes against live Postgres on ssh home
./seed_food_densities.py

# Apply all CSV densities idempotently in one transaction
./seed_food_densities.py --apply

# Print the raw SQL without executing it
./seed_food_densities.py --sql

# Audit after importing new cookbooks: list volume-measured foods lacking density
./seed_food_densities.py --missing
```

When `--missing` flags a new dry or semi-solid food, add a row to [data/densities.csv](data/densities.csv) using the source precedence in [docs/SOURCES.md](docs/SOURCES.md) and rerun `./seed_food_densities.py --apply`.

## Upgrading to a new Mealie release

1. Trigger the **Build density-patched Mealie image** GitHub Action with `mealie_version` set to the new upstream tag (for example, `v3.33.0`), or run `./build-local.sh v3.33.0 --deploy-home`
2. If `git apply` fails because upstream refactored `use-unit-conversion.ts`, clone upstream at the new tag, re-apply the ~30-line change, regenerate `density-conversion.patch` with `git diff > density-conversion.patch`, and commit it
3. Update the `image:` tag in `~/containers/mealie/docker-compose.yml` and restart the container

## 10-second rollback

Because all densities live inside Mealie's stock `ingredient_food_extras` table, rolling back to upstream requires zero database work:

1. Change `image:` in `~/containers/mealie/docker-compose.yml` back to `ghcr.io/mealie-recipes/mealie:v3.32.0`
2. Run `ssh home 'cd ~/containers/mealie && docker compose up -d mealie'`

Stock Mealie ignores the `density_g_per_ml` extras rows harmlessly.

## Why a thin patch repo instead of a full Mealie fork

A stale full fork (`github.com/cashpw/mealie`) carries the entire upstream commit history, drifts behind Mealie's bi-weekly releases, and forces manual rebases just to track a ~30-line frontend change. Keeping a standalone patch repository isolates the diff, the Dockerfile overlay, the CI workflow, and the CSV density table in one small repo that applies cleanly on top of any upstream tag.

If you decide to pitch this feature upstream later, sync `cashpw/mealie` with `mealie-recipes/mealie`, create a feature branch, and apply the patch directly:

```bash
git checkout -b feat/density-unit-conversion upstream/main
git apply /path/to/mealie-density-patch/density-conversion.patch
```

## Further reading

- [docs/PHILOSOPHY-AND-ARCHITECTURE.md](docs/PHILOSOPHY-AND-ARCHITECTURE.md) covers the cooking workflow problem, rejected alternatives, engineering invariants, and cookbook-import habits
- [docs/SOURCES.md](docs/SOURCES.md) documents the primary density references, conversion math, and offline anchor table
