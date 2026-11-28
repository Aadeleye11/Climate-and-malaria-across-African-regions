# Rwanda's Malaria Resurgence: What Modelled Estimates Miss

> **In one sentence:** I set out to test whether climate drove Rwanda's 2012-2017 malaria surge, and found a more
> basic problem first: the most widely used modelled malaria estimates (Malaria Atlas Project) don't show the surge
> at all. They give 64 cases per 1,000 at the 2017 peak, against WHO's case-based 711. In those modelled estimates,
> climate adds nothing beyond last year's numbers. In the real, case-based data, the surge years were unusually warm
> and dry.

![Rwanda's 2012-2017 malaria surge appears in WHO's numbers, not in MAP's model](figures/fig1_national_trend.png)

### Explore it yourself

**[Interactive explorer](docs/index.html)**: move through 2000-2025, switch the map between MAP incidence, change
since 2011, rainfall and temperature, click any district for its history, and change how the data is drawn
(fixed vs per-year colour scale, linear vs log axis). A short note explains what each choice does to the
picture. To open it, clone the repo and open `docs/index.html` in a browser; no server or build step is needed.

## The story of this project

### Where it started: did climate drive the surge?

Rwanda cut malaria sharply in the 2000s. WHO's estimated incidence fell from 180 cases per 1,000 people in 2000
to 37 in 2011. Then it rose every year to **711 per 1,000 in 2017**, before falling again to 54 by 2023
(WHO Global Health Observatory). Researchers have debated how much of this was driven by climate and how much by
other factors such as insecticide resistance, changes in bed-net and spraying campaigns, drug resistance and
population movement ([Karema et al. 2020](https://doi.org/10.1186/s12936-020-03407-1);
[Hay et al. 2002](https://doi.org/10.1016/s1471-4922(02)02374-7)). The question matters for health planning:
if climate drives malaria, climate data could help forecast where and when to send resources.

The original plan was the standard approach: take district-level malaria estimates from the
**Malaria Atlas Project (MAP)**, the main source of sub-national malaria estimates used in research and planning,
join them to rainfall and temperature, and ask three questions:

1. Does the district data show the post-2012 resurgence, and where was it worst?
2. How do rainfall and temperature line up with district incidence over time?
3. Can climate improve next-year predictions beyond a simple "same as last year" baseline?

### The turning point: the data didn't contain the event

The first sanity check, before any climate work, was simply to plot MAP's numbers. **The surge wasn't there.**
While WHO's case-based estimate rose 19-fold from 2011 to 2017 (37 -> 711 per 1,000), MAP's model estimate
*fell slightly* (71 -> 64). The surge isn't hidden by averaging either: no district in MAP's data comes close,
even at the top of its uncertainty range.

That changed what the project could answer. Asking "did climate cause the surge?" with data that doesn't show the
surge would be explaining something that isn't there. So the project was reframed around the gap itself, while still
running the full climate analysis as planned, because *how* climate relates to modelled estimates is part of the story.

### What the project answers now

| Question | Answer |
|---|---|
| **Do the standard modelled estimates capture Rwanda's resurgence?** *(the main question)* | **No.** MAP's estimates miss it almost entirely (64 vs 711 per 1,000 in 2017; the two series are uncorrelated over 2000-2024). |
| Where did MAP's district values rise after 2011? *(original Q1)* | Only in a few, mostly southern, districts, and only slightly (largest: Gisagara +45%). Not a highland pattern. |
| How does climate relate to MAP's district incidence? *(original Q2)* | Weakly, once geography and national trends are removed. 2 of 3 published hypotheses are partly or weakly supported; the highland temperature effect is not. |
| Does climate improve next-year predictions of MAP's values? *(original Q3)* | **No.** "Same as last year" beats every model, and adding climate makes every model worse. |
| Did the *real* surge years have unusual climate? *(added after the turning point)* | **Somewhat.** 2012-2017 was warmer and drier than average, and 2017 was the driest year on record. That's suggestive, not proof. |

### Why it matters

- **For anyone using modelled malaria estimates:** they're used for research, burden estimates and funding decisions.
  This is a concrete case where they missed a major resurgence when it mattered most. Check them against reported
  case data before drawing conclusions.
- **For the climate question:** the project shows what *can't* answer it (annual modelled estimates) and what could:
  monthly reported district cases plus data on bed nets, spraying and resistance.

## Data

| Source | What | Level | Years |
|---|---|---|---|
| [Malaria Atlas Project](https://data.malariaatlas.org) (MAP) | *P. falciparum* incidence: national and province tables, and ~5 km rasters (GBD 2025 release) | country, province, **district** (from rasters) | 2000-2025 |
| [WHO Global Health Observatory](https://www.who.int/data/gho) | WHO estimated malaria incidence (per 1,000 population at risk); reported confirmed cases; bed-net access; indoor spraying | national | 2000-2024 (confirmed cases, nets and spraying: 2015-2024) |
| [CHIRPS v3](https://doi.org/10.15780/G2JQ0P) | monthly rainfall, ~5.5 km | district (population-weighted) | 1999-2025 |
| [NASA POWER](https://power.larc.nasa.gov) | monthly temperature (mean/min/max) and humidity | district point (~55 km model cells) | 1999-2025 |
| [Copernicus DEM GLO-90](https://copernicus-dem-90m.s3.amazonaws.com) | elevation, 90 m | district (population-weighted) | static |
| [WorldPop](https://doi.org/10.5258/SOTON/WP00671) | population, 1 km, UN-adjusted | weights for district averages | 2000-2020 |
| [geoBoundaries](https://www.geoboundaries.org) | province (ADM1) and district (ADM2) boundaries | 5 provinces, 30 districts | 2020 / 2012 |

**How the district tables were built** (notebook 01):
- **Malaria:** MAP only publishes Rwanda's tables down to province level. District values are therefore built from
  MAP's ~5 km rasters, averaged within each district and **weighted by population**. Checked against MAP's own
  tables, this rebuilds the 5 province values within **1.6%** on average (a simple pixel average was 11.9% off)
  and the national value within **1.4%**.
- **Rainfall:** NASA POWER puts Rwanda's 30 districts into only **8 distinct climate records** (its cells are
  ~55 x 70 km), so rainfall comes from CHIRPS (~5.5 km) instead.
- **Temperature:** NASA POWER temperature is adjusted to each district's own elevation (-6.5 °C per km; POWER's own
  cells imply -6.1 °C/km). This gives 30 distinct series ranging from 15.5 °C (Nyabihu) to 21.3 °C (Bugesera).

## Key findings

**1. MAP's model misses the surge.** Between 2011 and 2017, WHO's estimated incidence rose **19-fold (37 -> 711 per
1,000)**. Reported confirmed cases alone reached 487 per 1,000 in 2017. MAP's estimate *fell* slightly (71 -> 64).
The two series agree in 2000-2002, then pull apart. Over 2000-2024 they are uncorrelated (r = -0.01). The surge
isn't hidden by averaging either: even the highest district upper 95% bound in MAP's data (Gisagara, 234 in 2017) is
far below WHO's national 711. *(Figures 1, 2)*

**2. In MAP's data, the small post-2011 rises are southern, not highland.** Only 9 of 29 districts have a 2012-2019
peak above their 2011 level. The largest is **Gisagara** (115 -> 167 per 1,000, +45%), and 5 of the top 8 are in
Southern Province, the only province whose average rose (+9.0). The rise is unrelated to elevation (r = 0.07).
*(Figure 3)*

![MAP district incidence in 2011, 2017 and 2025](figures/fig3_map_change.png)

**3. Nationally, the surge years were warm and dry.** Compared with the 2000-2025 average, 2012-2017 was 72 mm drier
and 0.20 °C warmer. Temperature rose every year from 2012 to 2017, and **2017, WHO's peak year, was the driest year
in the record** (272 mm below average). Year to year, WHO's incidence rose in warmer (r = +0.38) and drier (r = -0.44)
years; MAP's didn't. With only about 24 years this is suggestive, not conclusive. And the warmest years of all
(2023-2025) came with *low* incidence, so non-climate factors clearly matter too. *(Figure 4)*

![National rainfall, temperature and incidence](figures/fig4_climate_trends.png)

**4. Does climate improve prediction? No, not for MAP's district estimates.** Using a rolling evaluation (2009-2025,
29 districts, 493 predictions per model):

| Model | Avg. error (cases per 1,000) | Skill vs "same as last year" | Top-10 districts correctly flagged |
|---|---|---|---|
| **Same as last year (persistence)** | **7.34** | **0** | **8.7 / 10** |
| Ridge regression, last year's incidence only | 8.65 | -0.18 | 8.7 / 10 |
| Ridge regression, + climate | 9.40 | -0.28 | 8.5 / 10 |
| Gradient boosting, last year's incidence only | 9.38 | -0.28 | 8.2 / 10 |
| Gradient boosting, + climate | 10.49 | -0.43 | 8.4 / 10 |
| District average | 32.12 | -3.38 | 7.1 / 10 |

*(Log-target versions shown; raw-target versions and full metrics in [`figures/results_table.csv`](figures/results_table.csv).)*

Adding climate made **every** learned model worse (by 0.75 to 2.12 cases per 1,000) and helped in only 4-8 of 17
test years. Once each district is compared with itself and national trends are removed, climate's links to MAP's
incidence are weak (all |r| <= 0.21):

| Hypothesis (from published Rwanda studies) | Verdict in MAP's district data |
|---|---|
| **H1:** warmer temperatures raise malaria, especially in cool highlands | **Not supported.** Warmer-than-usual years had slightly *lower* incidence (r = -0.12; -0.19 a year later), no stronger in highlands |
| **H2:** moderate monthly rain (87-223 mm) raises risk; extremes lower it | **Partly.** More moderate-rain months last year -> slightly higher incidence (r = +0.12, 95% interval +0.06 to +0.17), but no upside-down U: wetter years had less malaria |
| **H3:** climate acts with a lag | **Weak support.** Previous-year links similar or slightly stronger than same-year |

*(Details in notebooks 02 and 03.)*

<details>
<summary><b>All figures</b> (click to expand)</summary>

| | |
|---|---|
| **Fig 2.** MAP incidence for all 30 districts, with 95% intervals | ![](figures/fig2_district_small_multiples.png) |
| **Fig 5.** Rainfall vs incidence, coloured by period | ![](figures/fig5_rain_vs_incidence.png) |
| **Fig 6.** Temperature vs incidence, coloured by period | ![](figures/fig6_temp_vs_incidence.png) |
| **Fig 7.** Climate-incidence correlations: raw vs within-district | ![](figures/fig7_correlation_heatmap.png) |
| **Fig 8.** Predicted vs actual: persistence and the best learned model | ![](figures/fig8_pred_vs_actual.png) |
| **Fig 9.** Skill vs persistence by year, with and without climate | ![](figures/fig9_skill_by_year.png) |

</details>

**Bottom line:** the project began by asking whether climate drove Rwanda's malaria surge, and ended up showing that
the standard modelled data can't answer that question, because it doesn't contain the surge. In MAP's estimates,
malaria is highly persistent and climate adds nothing beyond last year's value. That says more about the limits of
modelled estimates than about climate. The real surge, visible only in case-based data, coincided with warm, dry
years. Whether climate *caused* it remains open, and testing it properly needs monthly reported district case data.

## Method (short)

- **Unit:** district x year (30 x 26 = 780 rows). Burera is shown on maps but excluded from correlations and models:
  MAP gives it 0 in every year (it classes the district as having no stable transmission).
- **Features:** annual and seasonal rainfall (long rains Mar-May, short rains Sep-Dec), months with 87-223 mm,
  elevation-adjusted temperature, humidity, anomalies vs each district's own normal, and previous-year values.
  Pure functions in [`src/features.py`](src/features.py) with unit tests (`pytest -q`, 10 tests).
- **Hypothesis tests:** correlations after removing each district's average and each year's national average
  ("within-district, net of year"), with 95% intervals from resampling whole districts (or NASA POWER cells for
  temperature, since year-to-year temperature only varies across 8 cells).
- **Forecasting:** predict year *t* from information available at the end of year *t-1*. Rolling-origin
  (expanding window) evaluation, never a random split. Models: persistence, district mean, ridge (regularisation
  tuned on earlier years inside each training window), gradient boosting (fixed conservative settings). Each with and
  without climate. Climate anomalies are recomputed inside each training window so no future data leaks in.
- **Metrics:** MAE and RMSE (cases per 1,000), skill vs persistence, and **top-10 overlap** (of each year's 10
  highest-burden districts, how many the model also ranked top 10, a resource-targeting measure).
- One correction after the first modelling run (log-transforming last year's incidence for log-target models) is
  disclosed in notebook 03. It did not change any conclusion.

## Limitations

1. **Circularity.** MAP's incidence values are model estimates, not case counts, and MAP's models use environmental
   covariates, including climate. So some climate-incidence link is built into the data. (That should make climate
   look *more* useful here, so it doesn't explain the null result.)
2. **Modelled vs reported data.** MAP's estimates don't match WHO's case-based numbers during the surge (64 vs 711 per
   1,000 in 2017). District results describe MAP's estimates, not real case trends.
3. **Coarse climate.** Temperature and humidity come from ~55 km model cells (8 for all of Rwanda). Temperature is
   adjusted for elevation with one fixed lapse rate for every place and month. Kigali's small districts cover only 2
   rainfall pixels and 7 malaria pixels.
4. **Annual data.** Yearly incidence hides the seasonal peaks where climate acts fastest. Published studies find a
   lag of about 1 month, which annual data can't resolve.
5. **Missing drivers.** No data here on insecticide resistance, timing of bed-net campaigns and indoor spraying, drug
   resistance, rice irrigation and marshland farming, cross-border movement, or health-seeking behaviour. WHO data
   shows bed-net access dropped to 38% in 2019 (51-70% in the other years of 2015-2024).
6. **Small sample.** 29 districts x ~25 years, with population weights reused from 2020 for 2021-2025. National
   comparisons rest on about 24 years. Results are indicative, not definitive.
7. **Correlation, not causation.** This is not an operational early-warning system.

## What I'd do next

- Use **monthly reported district case data** from Rwanda's health information system (RBC/HMIS) to test climate
  where its effects actually show up: at the 1-2 month lag.
- Add **intervention data** (bed-net distribution dates, indoor spraying coverage, insecticide resistance surveys) to
  separate climate from programme effects.
- Use finer temperature data (e.g. ERA5-Land or CHIRTS) instead of elevation-adjusted coarse cells.
- Try a **district identity** feature as a sensitivity check (planned as optional; not run).

## Reproduce

1. **Clone and install** (Python 3.11+):
   ```bash
   git clone https://github.com/Aadeleye11/Climate-and-malaria-across-African-regions.git
   cd Climate-and-malaria-across-African-regions
   python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. **Download MAP data manually** from [data.malariaatlas.org](https://data.malariaatlas.org) into `data/raw/map/`:
   - Rwanda, *P. falciparum* incidence rate and infection prevalence, **National** level -> `National Unit-data.csv`
   - Same, **Subnational** level -> `Subnational Unit-data.csv`
   - **Pixel** level, global *P. falciparum* incidence rate (GBD 2025 release), all years ->
     `2026_GBD2025_Global_Pf_Incidence_Rate_2000.zip` (~784 MB; read in place, no need to unzip)
3. **Run the notebooks in order:** `01_data` -> `02_eda` -> `03_model`. Everything else (boundaries, WorldPop, NASA
   POWER, CHIRPS, elevation, WHO) downloads automatically and is cached in `data/raw/`. The first run takes about
   30 minutes (mostly CHIRPS); later runs work offline.
4. `pytest -q` runs the unit tests.
5. `python -m src.export_web` rebuilds the explorer's data file (`docs/data/rwanda.js`) from the processed tables.

The processed tables in `data/processed/` are committed, so notebooks 02 and 03 can run without step 2.

## Sources & citations

**Data**
- Malaria Atlas Project (2026). Global *P. falciparum* incidence rate (GBD 2025 release), and Rwanda national and
  subnational estimates. [malariaatlas.org](https://malariaatlas.org). Licensed
  [CC BY 3.0](https://malariaatlas.org/open-access-policy/). Methodology: Weiss DJ, Lucas TCD, Nguyen M, et al. (2019).
  Mapping the global prevalence, incidence, and mortality of *Plasmodium falciparum*, 2000-17: a spatial and temporal
  modelling study. *The Lancet* 394:322-331. [doi:10.1016/S0140-6736(19)31097-9](https://doi.org/10.1016/S0140-6736(19)31097-9)
- World Health Organization. Global Health Observatory: estimated malaria incidence (per 1,000 population at risk),
  reported confirmed malaria cases, ITN access, IRS coverage. [who.int/data/gho](https://www.who.int/data/gho).
  CC BY-NC-SA 3.0 IGO.
- Funk C, Peterson P, Harrison L, et al. (2026). The Climate Hazards Center Infrared Precipitation with Stations,
  Version 3. *Scientific Data* 13:718. [doi:10.1038/s41597-026-07096-4](https://doi.org/10.1038/s41597-026-07096-4).
  Data: [doi:10.15780/G2JQ0P](https://doi.org/10.15780/G2JQ0P). Earlier version: Funk C, et al. (2015).
  *Scientific Data* 2:150066. [doi:10.1038/sdata.2015.66](https://doi.org/10.1038/sdata.2015.66)
- These data were obtained from the NASA Langley Research Center (LaRC) POWER Project funded through the NASA Earth
  Science/Applied Science Program. [power.larc.nasa.gov](https://power.larc.nasa.gov)
- Copernicus DEM GLO-90. © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS
  by the European Union and ESA; all rights reserved.
- WorldPop (2020). Global 1km Population total adjusted to match the corresponding UNPD estimate. University of
  Southampton. [doi:10.5258/SOTON/WP00671](https://doi.org/10.5258/SOTON/WP00671). CC BY 4.0.
- Runfola D, Anderson A, Baier H, et al. (2020). geoBoundaries: A global database of political administrative
  boundaries. *PLOS ONE* 15:e0231866. [doi:10.1371/journal.pone.0231866](https://doi.org/10.1371/journal.pone.0231866).
  CC BY 4.0.

**Papers referenced**
- Karema C, Wen S, Sidibe A, et al. (2020). History of malaria control in Rwanda: implications for future elimination
  in Rwanda and other malaria-endemic countries. *Malaria Journal* 19:356.
  [doi:10.1186/s12936-020-03407-1](https://doi.org/10.1186/s12936-020-03407-1)
- Rubuga FK, Ahmed A, Siddig E, et al. (2024). Potential impact of climatic factors on malaria in Rwanda between 2012
  and 2021: a time-series analysis. *Malaria Journal* 23:274.
  [doi:10.1186/s12936-024-05097-5](https://doi.org/10.1186/s12936-024-05097-5)
- Rubuga FK, Moraga P, Ahmed A, et al. (2024). Spatio-temporal dynamics of malaria in Rwanda between 2012 and 2022: a
  demography-specific analysis. *Infectious Diseases of Poverty* 13:67.
  [doi:10.1186/s40249-024-01237-w](https://doi.org/10.1186/s40249-024-01237-w)
- Hay SI, Rogers DJ, Randolph SE, et al. (2002). Hot topic or hot air? Climate change and malaria resurgence in East
  African highlands. *Trends in Parasitology* 18:530-534.
  [doi:10.1016/s1471-4922(02)02374-7](https://doi.org/10.1016/s1471-4922(02)02374-7)

## About

Built by Ayomide, software engineering student, Kigali. [LinkedIn: TODO] · [GitHub](https://github.com/Aadeleye11)
