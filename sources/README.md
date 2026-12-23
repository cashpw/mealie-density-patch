# Primary density references

This directory embeds open and public-domain reference artifacts used to audit [data/densities.csv](../data/densities.csv).

## Included files

- [king-arthur-baking-weights.md](king-arthur-baking-weights.md): Paraphrased factual weight-to-volume reference table (185 baking and pantry ingredients) compiled from King Arthur Baking's Ingredient Weight Chart (`https://www.kingarthurbaking.com/learn/ingredient-weight-chart`). Records only non-copyrightable physical measurements (`g / US cup`, `g / tbsp`, `g / tsp`, `g/ml`) without reproducing webpage prose or layout.
- [fao-infoods-density-database-v2-2012.pdf](fao-infoods-density-database-v2-2012.pdf): FAO/INFOODS Density Database Version 2.0 (Charrondiere et al., 2012), downloaded from the official FAO archive (`https://www.fao.org/4/ap815e/ap815e.pdf`). Provides bulk food densities (`g/ml`) across international pantry staples.
- [usda-fdc-reference-extract.csv](usda-fdc-reference-extract.csv): Public-domain (CC0 1.0) extract of 54 verified USDA FoodData Central SR Legacy records (`fdc_id`, `food_description`, `measure_label`, `grams`, `ml`, `density_g_per_ml`, `dataset`) anchoring spices, starches, cheeses, grains, legumes, nuts, and tomato products in `data/densities.csv`.
