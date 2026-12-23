#!/usr/bin/env python3
"""Seed and audit Mealie ingredient_food_extras density_g_per_ml values.

Reads food densities from data/densities.csv relative to this script.

Modes:
  (default)   Dry-run preview matching data/densities.csv against live Postgres
              (or --snapshot <path> for offline preview).
  --missing   List used volume-measured foods lacking density_g_per_ml,
              grouped into potential dry/semi-solid candidates vs known liquids.
  --sql       Print idempotent Postgres SQL to stdout without executing.
  --apply     Pipe idempotent SQL into Postgres via psql.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
import textwrap
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

CUP_ML = 236.5882365
EXTRA_KEY = "density_g_per_ml"
DEFAULT_CSV_PATH = Path(__file__).resolve().parent / "data" / "densities.csv"

VOLUME_UNITS: frozenset[str] = frozenset({
    "cup",
    "tablespoon",
    "teaspoon",
    "fluid ounce",
    "pint",
    "quart",
    "milliliter",
    "liter",
})

# Liquids intentionally left without density_g_per_ml so Metric displays ml/L.
KNOWN_LIQUID_NAMES: frozenset[str] = frozenset({
    "almond milk",
    "apple cider vinegar",
    "avocado oil",
    "balsamic vinegar",
    "beaf simmering broth",
    "beef broth",
    "bourbon",
    "brandy",
    "browning liquid",
    "buttermilk",
    "campari",
    "canola oil",
    "chicken broth",
    "chicken stock",
    "chinkiang",
    "club soda",
    "coconut milk",
    "coffee",
    "cognac",
    "cream",
    "enchilada sauce",
    "evaporated milk",
    "extra virgin olive oil",
    "fish sauce",
    "half and half",
    "heavy cream",
    "lemon juice",
    "light soy sauce",
    "lime juice",
    "low sodium chicken broth",
    "marinara sauce",
    "milk",
    "neutral oil",
    "oil",
    "olive oil",
    "peanut oil",
    "prosecco",
    "red wine",
    "rice vinegar",
    "sesame oil",
    "sherry",
    "sherry vinegar",
    "simple syrup",
    "soy sauce",
    "sriracha",
    "sweet pickle brine",
    "tamari",
    "tomato sauce",
    "vegan worcestershire",
    "vegetable broth",
    "vegetable oil",
    "vegetable stock",
    "vinegar",
    "vodka",
    "walnut oil",
    "water",
    "whisky",
    "white wine",
    "white wine vinegar",
    "whole milk",
    "worcestershire sauce",
})

KNOWN_LIQUID_SUFFIXES: tuple[str, ...] = (
    " broth",
    " cream",
    " extract",
    " juice",
    " liqueur",
    " milk",
    " oil",
    " stock",
    " vinegar",
    " water",
    " wine",
)

NON_LIQUID_SUFFIX_EXCEPTIONS: frozenset[str] = frozenset({
    "cream cheese",
    "sour cream",
    "whipped cream",
    "condensed milk",
    "hoisin sauce",
    "applesauce",
    "sun-dried tomato in oil",
})


@dataclass(frozen=True)
class DensityRow:
  food_name: str
  density_g_per_ml: float
  grams_per_us_cup: float
  category: str
  source: str
  source_detail: str


@dataclass(frozen=True)
class LiveFoodUsage:
  food_name: str
  current_density: str
  units: tuple[str, ...]
  uses: int


def load_densities(csv_path: Path) -> Mapping[str, DensityRow]:
  """Loads and validates food density rows from CSV."""
  rows: dict[str, DensityRow] = {}
  with csv_path.open("r", encoding="utf-8", newline="") as handle:
    reader = csv.DictReader(handle)
    for line_no, raw in enumerate(reader, start=2):
      name = (raw.get("food_name") or "").strip().lower()
      if not name:
        continue
      density = float(raw["density_g_per_ml"])
      if density <= 0:
        raise ValueError(f"{csv_path}:{line_no}: density must be > 0 for {name!r}")
      if name in rows:
        raise ValueError(f"{csv_path}:{line_no}: duplicate food_name {name!r}")
      rows[name] = DensityRow(
          food_name=name,
          density_g_per_ml=density,
          grams_per_us_cup=float(raw["grams_per_us_cup"]),
          category=(raw.get("category") or "").strip(),
          source=(raw.get("source") or "").strip(),
          source_detail=(raw.get("source_detail") or "").strip(),
      )
  return rows


def sql_quote(value: str) -> str:
  return "'" + value.replace("'", "''") + "'"


def build_seed_sql(densities: Mapping[str, DensityRow]) -> str:
  """Builds an idempotent Postgres transaction upserting density_g_per_ml."""
  value_lines = ",\n".join(
      f"  ({sql_quote(name)}, {sql_quote(f'{row.density_g_per_ml:.3f}')})"
      for name, row in sorted(densities.items())
  )
  return textwrap.dedent(f"""\
      BEGIN;

      WITH seed(food_name, density) AS (
        VALUES
      {value_lines}
      ),
      matched AS (
        SELECT f.id AS food_id, s.density
        FROM seed s
        JOIN ingredient_foods f ON LOWER(f.name) = s.food_name
      ),
      removed AS (
        DELETE FROM ingredient_food_extras e
        USING matched m
        WHERE e.ingredient_food_id = m.food_id AND e.key_name = {sql_quote(EXTRA_KEY)}
        RETURNING e.ingredient_food_id
      )
      INSERT INTO ingredient_food_extras (ingredient_food_id, key_name, value)
      SELECT food_id, {sql_quote(EXTRA_KEY)}, density
      FROM matched;

      COMMIT;
      """)


def is_known_liquid(food_name: str) -> bool:
  """Returns True when food_name is a liquid intentionally left untagged."""
  lower = food_name.strip().lower()
  if lower in NON_LIQUID_SUFFIX_EXCEPTIONS:
    return False
  if lower in KNOWN_LIQUID_NAMES:
    return True
  return any(lower.endswith(suffix) for suffix in KNOWN_LIQUID_SUFFIXES)


def build_psql_command(
    ssh_host: str,
    container: str,
    db: str,
    user: str,
    extra_args: Sequence[str] = (),
) -> list[str]:
  psql_cmd = [
      "psql",
      "-v",
      "ON_ERROR_STOP=1",
      "-U",
      user,
      "-d",
      db,
      *extra_args,
  ]
  if ssh_host:
    return ["ssh", ssh_host, "docker", "exec", "-i", container, *psql_cmd]
  return psql_cmd


def query_live_foods(
    ssh_host: str,
    container: str,
    db: str,
    user: str,
) -> Sequence[LiveFoodUsage]:
  """Fetches all foods used in recipes along with units and current density."""
  query = textwrap.dedent(f"""\
      SELECT LOWER(f.name) AS food_name,
             COALESCE(e.value, '') AS current_density,
             string_agg(DISTINCT COALESCE(LOWER(u.name), ''), '|'
                        ORDER BY COALESCE(LOWER(u.name), '')) AS units,
             count(*) AS uses
      FROM recipes_ingredients ri
      JOIN ingredient_foods f ON f.id = ri.food_id
      LEFT JOIN ingredient_units u ON u.id = ri.unit_id
      LEFT JOIN ingredient_food_extras e
             ON e.ingredient_food_id = f.id AND e.key_name = {sql_quote(EXTRA_KEY)}
      GROUP BY LOWER(f.name), e.value
      ORDER BY LOWER(f.name);
      """)
  cmd = build_psql_command(ssh_host, container, db, user, extra_args=("--csv",))
  proc = subprocess.run(cmd, input=query, text=True, capture_output=True, check=False)
  if proc.returncode != 0:
    raise RuntimeError(
        f"psql query failed (exit {proc.returncode}): {proc.stderr.strip()}"
    )

  results: list[LiveFoodUsage] = []
  reader = csv.DictReader(io.StringIO(proc.stdout))
  for row in reader:
    raw_units = [u for u in (row.get("units") or "").split("|") if u]
    results.append(
        LiveFoodUsage(
            food_name=row["food_name"],
            current_density=(row.get("current_density") or "").strip(),
            units=tuple(raw_units),
            uses=int(row["uses"]),
        )
    )
  return results


def partition_missing_volume_foods(
    live_foods: Sequence[LiveFoodUsage],
) -> tuple[list[LiveFoodUsage], list[LiveFoodUsage]]:
  """Splits untagged volume-measured foods into candidates and known liquids."""
  candidates: list[LiveFoodUsage] = []
  liquids: list[LiveFoodUsage] = []
  for item in live_foods:
    if item.current_density:
      continue
    if not any(unit in VOLUME_UNITS for unit in item.units):
      continue
    if is_known_liquid(item.food_name):
      liquids.append(item)
    else:
      candidates.append(item)

  candidates.sort(key=lambda x: (-x.uses, x.food_name))
  liquids.sort(key=lambda x: (-x.uses, x.food_name))
  return candidates, liquids


def print_missing_report(live_foods: Sequence[LiveFoodUsage]) -> None:
  candidates, liquids = partition_missing_volume_foods(live_foods)
  print(
      f"Volume-measured used foods lacking {EXTRA_KEY}: "
      f"{len(candidates)} candidate(s), {len(liquids)} known liquid(s)"
  )

  print("\nPotential dry/semi-solid candidates (review and add to data/densities.csv):")
  if not candidates:
    print("  (none)")
  else:
    print(f"  {'Uses':>4}  {'Food':<34} {'Volume units'}")
    for item in candidates:
      vol_units = ", ".join(u for u in item.units if u in VOLUME_UNITS)
      print(f"  {item.uses:4d}  {item.food_name:<34} {vol_units}")

  print("\nKnown liquids (intentionally untagged; stay in ml/L):")
  if not liquids:
    print("  (none)")
  else:
    print(f"  {'Uses':>4}  {'Food':<34} {'Volume units'}")
    for item in liquids:
      vol_units = ", ".join(u for u in item.units if u in VOLUME_UNITS)
      print(f"  {item.uses:4d}  {item.food_name:<34} {vol_units}")


def print_dry_run_live(
    densities: Mapping[str, DensityRow],
    live_foods: Sequence[LiveFoodUsage],
) -> None:
  by_name = {item.food_name: item for item in live_foods}
  matched: list[tuple[int, str, DensityRow, str]] = []
  unmatched: list[str] = []

  for name, row in densities.items():
    live = by_name.get(name)
    if live is None:
      unmatched.append(name)
      continue
    target = f"{row.density_g_per_ml:.3f}"
    if not live.current_density:
      status = "NEW"
    elif live.current_density != target:
      status = f"UPDATE ({live.current_density} -> {target})"
    else:
      status = "OK"
    matched.append((live.uses, name, row, status))

  matched.sort(key=lambda r: (-r[0], r[1]))
  new_count = sum(1 for _, _, _, s in matched if s == "NEW")
  update_count = sum(1 for _, _, _, s in matched if s.startswith("UPDATE"))
  total_uses = sum(r[0] for r in matched)

  print(f"CSV density table: {len(densities)} foods")
  print(
      f"Live Postgres match: {len(matched)}/{len(densities)} mapped foods used in recipes "
      f"({total_uses} ingredient uses; {new_count} new, {update_count} updated)"
  )
  if unmatched:
    print(f"Not currently used in recipes ({len(unmatched)}): {', '.join(sorted(unmatched))}")

  pending = [row for row in matched if row[3] != "OK"]
  if pending:
    print("\nPending inserts/updates:")
    print(f"  {'Uses':>4}  {'Food':<32} {'g/ml':>6}  {'g/cup':>6}  {'Status'}")
    for uses, name, row, status in pending:
      print(
          f"  {uses:4d}  {name:<32} {row.density_g_per_ml:6.3f}  "
          f"{row.grams_per_us_cup:6.1f}  {status}"
      )

  print("\nTop 20 matched foods by usage:")
  print(f"  {'Uses':>4}  {'Food':<32} {'g/ml':>6}  {'g/cup':>6}  {'Source':<12} {'Status'}")
  for uses, name, row, status in matched[:20]:
    print(
        f"  {uses:4d}  {name:<32} {row.density_g_per_ml:6.3f}  "
        f"{row.grams_per_us_cup:6.1f}  {row.source:<12} {status}"
    )
  print("\nDry run complete. Pass --sql to print SQL, --apply to seed, or --missing to audit.")


def print_dry_run_snapshot(
    densities: Mapping[str, DensityRow],
    snapshot_path: Path,
) -> None:
  data = json.loads(snapshot_path.read_text(encoding="utf-8"))
  used_foods = data.get("used_foods", [])
  by_lower = {f["name"].lower(): f for f in used_foods}
  matched = [
      (by_lower[name].get("uses", 0), name, row)
      for name, row in densities.items()
      if name in by_lower
  ]
  unmatched = [name for name in densities if name not in by_lower]
  matched.sort(key=lambda row: (-row[0], row[1]))
  total_uses = sum(row[0] for row in matched)

  print(f"CSV density table: {len(densities)} foods")
  print(
      f"Snapshot match ({snapshot_path.name}): "
      f"{len(matched)}/{len(densities)} mapped foods found "
      f"({total_uses} ingredient uses covered)"
  )
  if unmatched:
    print(f"Unmatched keys ({len(unmatched)}): {', '.join(sorted(unmatched))}")
  print("\nTop 25 matched foods by usage:")
  print(f"  {'Uses':>4}  {'Food':<32} {'g/ml':>6}  {'g/cup':>6}  {'Source'}")
  for uses, name, row in matched[:25]:
    print(
        f"  {uses:4d}  {name:<32} {row.density_g_per_ml:6.3f}  "
        f"{row.grams_per_us_cup:6.1f}  {row.source}"
    )
  print("\nDry run complete. Pass --sql to print SQL or --apply to execute via psql.")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
  parser = argparse.ArgumentParser(
      description="Seed and audit ingredient_food_extras.density_g_per_ml in Mealie Postgres."
  )
  parser.add_argument(
      "--csv",
      type=Path,
      default=DEFAULT_CSV_PATH,
      help=f"Path to densities CSV (default: {DEFAULT_CSV_PATH}).",
  )
  parser.add_argument(
      "--snapshot",
      type=Path,
      default=None,
      help="Optional mealie-snapshot.json path for offline dry-run preview.",
  )
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument(
      "--missing",
      action="store_true",
      help="Query live Postgres for used volume-measured foods lacking density_g_per_ml.",
  )
  mode.add_argument(
      "--sql",
      action="store_true",
      help="Print idempotent SQL to stdout without executing.",
  )
  mode.add_argument(
      "--apply",
      action="store_true",
      help="Apply idempotent SQL via psql stdin.",
  )
  parser.add_argument(
      "--ssh-host",
      default="home",
      help="SSH host running the Postgres container (empty string for local psql).",
  )
  parser.add_argument(
      "--container",
      default="mealie-postgres",
      help="Docker container name for Postgres (used when --ssh-host is set).",
  )
  parser.add_argument("--db", default="mealie", help="Postgres database name.")
  parser.add_argument("--user", default="mealie", help="Postgres user name.")
  return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
  args = parse_args(argv)
  densities = load_densities(args.csv)

  if args.sql:
    sys.stdout.write(build_seed_sql(densities))
    return 0

  if args.missing:
    live_foods = query_live_foods(args.ssh_host, args.container, args.db, args.user)
    print_missing_report(live_foods)
    return 0

  if args.apply:
    sql = build_seed_sql(densities)
    cmd = build_psql_command(args.ssh_host, args.container, args.db, args.user)
    proc = subprocess.run(cmd, input=sql, text=True, check=False)
    return proc.returncode

  if args.snapshot is not None:
    print_dry_run_snapshot(densities, args.snapshot)
    return 0

  live_foods = query_live_foods(args.ssh_host, args.container, args.db, args.user)
  print_dry_run_live(densities, live_foods)
  return 0


if __name__ == "__main__":
  raise SystemExit(main())
