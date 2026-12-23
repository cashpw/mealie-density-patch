# Philosophy and architecture

This document explains why stock Mealie's unit switcher falls short for mixed imperial and metric cooking, why a thin frontend patch on `ingredient_food_extras` beat heavier alternatives, and how the patch pairs with cookbook-import habits.

## The cooking workflow tension

Weeknight cooking at 1-2x scale favors imperial volume measures (`tsp`, `tbsp`, `cup`) because grabbing a scoop is faster than zeroing a scale for small pours. Batch cooking at 3x+ scale reverses that trade-off: scooping `9 cups` of flour or `3 cups` of brown sugar is slow and inconsistent, while pouring straight into a bowl on a digital gram scale is fast and repeatable.

Mealie v3 added a client-side unit switcher (`As written`, `Metric`, `Imperial`) that converts ingredients on the fly and feeds both the ingredient list and step-ingredient chips. However, stock Mealie restricts conversion to same-dimension math (`volume -> volume` and `mass -> mass`). Switching an imperial recipe to Metric turns `1/4 cup all purpose flour` into `60 ml`, which no cook measures in a graduated cylinder. Upstream maintainers treat per-ingredient density tables as out of scope for core because flour packing, salt grinds, and regional cups vary.

## Alternatives weighed and rejected

| Approach | Rebase surface | Alembic hazard | Rollback | Mobile and PWA | Verdict |
| --- | --- | --- | --- | --- | --- |
| 1. Frontend patch on `food.extras` | 1 TS file (~30 LOC) | Zero | 10-second image swap | Native | Selected |
| 2. Dual-unit DB columns (`alt_quantity`) | 15-25+ full-stack files | High (~6 migrations/mo) | Manual DB downgrade | Native | Rejected |
| 3A. Browser userscript | 0 Mealie files | Zero | Disable script | Broken on iOS/PWA | Rejected |
| 3B. Unpatched Option C convention | 0 Mealie files | Zero | N/A | Native | Fallback |

Approach 2 (dual-unit database columns) is a maintenance trap. Mealie merged 19 Alembic migrations in 3 months (~6 per month), so a forked linear migration head collides on almost every release and risks leaving the server stuck behind security fixes. It also forces authoring two measurements on every ingredient line instead of tagging density once per food.

Approach 3A (browser userscript) avoids building images, but userscripts are fragile across Nuxt SPA rebuilds and impractical on phones, tablets, and installed PWAs in the kitchen.

Approach 3B (staying unpatched on Option C conventions) remains the zero-maintenance fallback if you ever stop building patched images. Rolling back to stock Mealie takes 10 seconds and keeps all recipes intact.

## Key engineering decisions

### Storing densities in `ingredient_food_extras`

Mealie's `IngredientFoodOut.loader_options()` already eager-loads `ingredient_food_extras` into every `GET /api/recipes/{slug}` response, exposing `ingredient.food.extras` to the frontend with zero backend changes. Because the converter reads `ingredient.food.extras.density_g_per_ml` directly inside `use-unit-conversion.ts`, both the main ingredient list and step-ingredient chips (`ingredientReferences`) update automatically, and the serving scaler (`scale`) flows through without extra wiring. Invalid, missing, or non-positive values fall back cleanly to stock same-dimension conversion.

### The 30 ml spoon-to-gram threshold

Standard 1 g kitchen scales drift by 1-2 g, making `2 g cumin` or `4 g baking powder` less accurate and slower than using a measuring spoon at 1x scale. When converting volume to Metric, the patch checks `magnitude * scale < 30` (30 ml is roughly 2 tbsp). Below 30 ml, the ingredient stays in its authored spoon unit; once you scale a recipe up for batch cooking so the scaled volume crosses 30 ml, it converts automatically to grams. For example, `1 tsp baking powder` (~4.93 ml) stays `1 tsp` at 1x and converts to `31 g` at 7x (~34.5 ml).

### Leaving liquids untagged

Water, milk, broths, oils, vinegars, juices, extracts, and spirits carry no `density_g_per_ml` row. Leaving them untagged keeps them on Mealie's stock volume-to-volume path so Metric displays `ml` and `L` for measuring pitchers while dry and semi-solid staples convert to `g` and `kg`.

Bulk produce and meats measured by weight or count (such as potatoes or chicken breast) also stay untagged. Because the patch converts Metric mass to US volume (`magnitude / density`) when switching to US Imperial, tagging `russet potato` would turn `1 kg russet potato` into cups instead of `2.25 lb`.

### Matching Mealie's US cup constant

All CSV values derive from `1 US cup = 236.5882365 ml` (`1 tbsp = 14.78676478 ml`, `1 tsp = 4.92892159 ml`). Matching Mealie's internal `STANDARDIZED_UNITS` base constant guarantees round-trip stability: `1/4 cup` of all-purpose flour (`0.507 g/ml`) converts to `30 g` in Metric, and `30 g` converts back to `1/4 cup` in US Imperial.

### Known boundaries

- **`RepositoryFood.merge()` drops `extras`**: Mealie's food merge operation does not copy `ingredient_food_extras` from the source food onto the target food before deleting the source. After merging duplicate foods in the UI, rerun `./seed_food_densities.py --apply` to restore any dropped density rows
- **Backend shopping-list merging**: Shopping-list aggregation runs on the Python backend with `pint` and merges only same-dimension units from raw recipe rows. It does not read `density_g_per_ml` or browser `unitSystem` preferences
- **Frontend SPA overlay path**: `Dockerfile.density` replaces `/opt/mealie/lib/python3.14/site-packages/mealie/frontend`. If a future Mealie release upgrades its Python minor version (for example, to Python 3.15), update that single path in `Dockerfile.density`

## Cookbook-import good habits

The density patch works best when imported recipes follow clean food, unit, and taxonomy hygiene:

1. **Meal Planner 8-category contract**: Assign 1-3 categories strictly from the 8 canonical slots (`Breakfast`, `Lunch`, `Dinner`, `Side`, `Snack`, `Drink`, `Dessert`, `Sauce & Component`). Mealie's native `meal_plan_rules` filter on the first 7 category slugs while leaving `Sauce & Component` out of random meal selection. Keep tags lowercase, singular, and descriptive without duplicating categories
2. **Step-ingredient link ordering**: Finalize and normalize all ingredient rows before attaching step `ingredientReferences`. Re-parsing ingredients later regenerates `reference_id` UUIDs and silently orphans step links
3. **Option C measurement rules for new imports**: Keep spices, leaveners, extracts, and small pours (`<= 3 tbsp`) in `tsp`/`tbsp`; convert liquids above spoons to `ml`/`L`; record dense solids, fats (`>= 4 tbsp` butter), cheeses, grains, and meats in `g`/`kg`; keep whole produce and eggs as natural counts; avoid `stick`, `quart`, `pint`, `fl oz`, `oz`, and `lb` on new imports
4. **Canonical food names**: Use lowercase singular food names (`chicken breast`, `russet potato`, `molasses`) and move prep state, temperature, or packaging (`boneless, skinless`, `frozen`, `cooked`) into `note`. Keep culinary-distinct forms separate (salt grinds, sugar types, flour types, fresh vs. dried herbs)
5. **Post-import density audit**: After importing a batch of recipes, run `./seed_food_densities.py --missing` to surface any new volume-measured dry or semi-solid foods, add them to `data/densities.csv`, and run `./seed_food_densities.py --apply`
