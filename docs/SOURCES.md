# Density data sources and methodology

All densities in [data/densities.csv](../data/densities.csv) use explicit primary source attribution so every number can be audited, reproduced, or updated without guessing where it came from.

## Primary sources in precedence order

When sources overlap, values follow this precedence order:

1. **King Arthur Baking Ingredient Weight Chart** (`king_arthur`): Primary reference for North American baking staples (flours, sugars, cocoa, butter, shredded and grated cheeses, oats, chocolate chips, nuts, baking powder, yeast, and salt grinds). Baking recipes in US cookbooks align closely with King Arthur's spooned-and-leveled flour standard (`120 g/cup` for all-purpose and bread flour).
2. **USDA FoodData Central SR Legacy and Foundation Foods** (`usda_fdc`): Primary reference for spices, dried herbs, starches, grains, legumes, nut varieties, dairy, pastes, and produce where gram weights per cup, tablespoon, or teaspoon are standardized in public domain nutrition tables.
3. **FAO/INFOODS Density Database v2.0** (`fao_infoods`, Charrondiere et al., 2012): Reference for bulk food densities (`g/ml`) across international staples (sweetened condensed milk, margarine, brown rice, dry lentils, applesauce) and cross-check for honey, butter, and table salt.
4. **Derived ratios** (`derived`): Used only for specialty pantry items absent from the three primary tables (for example, `gochujang`, `fermented soybean and chili paste`, `xanthan gum`, `flaky salt`, `mung bean flour`). Each derived row records its anchor ratio in `source_detail`.

## Conversion formula

Mealie stores unit conversion factors using exact US customary constants:

- `1 US cup = 236.5882365 ml`
- `1 US tablespoon = 14.78676478 ml` (`cup / 16`)
- `1 US teaspoon = 4.92892159 ml` (`cup / 48`)

Every row in `data/densities.csv` converts a source weight into `density_g_per_ml` rounded to 3 decimal places:

```text
density_g_per_ml = grams_per_us_cup / 236.5882365
density_g_per_ml = grams_per_tbsp   / 14.78676478
density_g_per_ml = grams_per_tsp    / 4.92892159
```

Using Mealie's exact cup constant keeps round-trip conversions accurate within Mealie's 2.5% metric rounding step (`0.25 cup * 236.5882365 ml * 0.507 g/ml = 29.99 g`, which rounds cleanly to `30 g`).

## Embedded primary references

All three primary references are stored offline under [sources/README.md](../sources/README.md):

- [sources/king-arthur-baking-weights.md](../sources/king-arthur-baking-weights.md): Paraphrased factual weight-to-volume table (185 ingredients) compiled from King Arthur Baking's Ingredient Weight Chart
- [sources/usda-fdc-reference-extract.csv](../sources/usda-fdc-reference-extract.csv): Public-domain (CC0 1.0) USDA FoodData Central SR Legacy reference extract covering 54 core USDA-sourced rows
- [sources/fao-infoods-density-database-v2-2012.pdf](../sources/fao-infoods-density-database-v2-2012.pdf): Official FAO/INFOODS Density Database v2.0 (2012)

## Copyright hygiene

Facts and physical measurements (such as the gram weight of a cup of flour or a teaspoon of cinnamon) are non-copyrightable data. Rather than scraping King Arthur Baking's copyrighted HTML or prose descriptions, [sources/king-arthur-baking-weights.md](../sources/king-arthur-baking-weights.md) paraphrases only the factual measurements into our own Markdown table and cites the live chart (`https://www.kingarthurbaking.com/learn/ingredient-weight-chart`).

## Core offline anchor table

Keep this compact reference table handy when adding new rows to `data/densities.csv` after running `./seed_food_densities.py --missing`:

| Food | g/ml | g / US cup | g / tbsp | g / tsp | Primary source |
| --- | --- | --- | --- | --- | --- |
| All-purpose or bread flour | 0.507 | 120.0 | 7.5 | 2.5 | `king_arthur` |
| Cake flour | 0.482 | 114.0 | 7.1 | 2.4 | `usda_fdc` |
| Whole-wheat flour | 0.478 | 113.1 | 7.1 | 2.4 | `king_arthur` |
| Cornstarch | 0.541 | 128.0 | 8.0 | 2.7 | `usda_fdc` |
| Granulated sugar | 0.845 | 199.9 | 12.5 | 4.2 | `king_arthur` |
| Packed brown sugar | 0.900 | 212.9 | 13.3 | 4.4 | `king_arthur` |
| Powdered sugar | 0.478 | 113.1 | 7.1 | 2.4 | `king_arthur` |
| Honey or molasses | 1.437 | 340.0 | 21.2 | 7.1 | `king_arthur` |
| Maple syrup | 1.320 | 312.3 | 19.5 | 6.5 | `king_arthur` |
| Butter or margarine | 0.959 | 226.9 | 14.2 | 4.7 | `king_arthur` / `fao_infoods` |
| Cream cheese, sour cream, yogurt | 0.960 | 227.1 | 14.2 | 4.7 | `king_arthur` |
| Shredded hard/semi-hard cheese | 0.478 | 113.1 | 7.1 | 2.4 | `king_arthur` |
| Grated parmesan or pecorino | 0.423 | 100.1 | 6.3 | 2.1 | `king_arthur` |
| Cocoa powder | 0.355 | 84.0 | 5.2 | 1.7 | `king_arthur` |
| Chocolate chips or chopped | 0.719 | 170.1 | 10.6 | 3.5 | `king_arthur` |
| Rolled oats | 0.376 | 89.0 | 5.6 | 1.9 | `king_arthur` |
| Uncooked white rice | 0.837 | 198.0 | 12.4 | 4.1 | `king_arthur` |
| Cooked white rice | 0.668 | 158.0 | 9.9 | 3.3 | `usda_fdc` |
| Peanut butter | 1.141 | 269.9 | 16.9 | 5.6 | `king_arthur` |
| Table salt (fine) | 1.217 | 287.9 | 18.0 | 6.0 | `king_arthur` / `fao_infoods` |
| Diamond Crystal kosher salt | 0.609 | 144.1 | 9.0 | 3.0 | `king_arthur` |
| Baking powder | 0.900 | 212.9 | 13.3 | 4.4 | `king_arthur` |
| Baking soda | 0.933 | 220.7 | 13.8 | 4.6 | `usda_fdc` |
| Active dry or instant yeast | 0.629 | 148.8 | 9.3 | 3.1 | `king_arthur` |
| Ground spices (typical) | 0.467 | 110.5 | 6.9 | 2.3 | `usda_fdc` |
| Dried leafy herbs (typical) | 0.243 | 57.5 | 3.6 | 1.2 | `usda_fdc` |
| Tomato paste | 1.107 | 261.9 | 16.4 | 5.5 | `usda_fdc` |
| Miso paste | 1.150 | 272.1 | 17.0 | 5.7 | `usda_fdc` |
