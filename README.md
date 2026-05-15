# Digital Divide in Indian E-commerce

Scraped 15,000 Play Store reviews from Amazon, Flipkart and Meesho to test whether
feature-heavy apps hurt Tier-2/3 city users more than metro users. Built a multilingual
NLP pipeline to score UI friction in reviews (English + Hindi + Marathi keywords) and
ran an OLS regression to isolate the effect of complexity on satisfaction.



## Results at a glance

| App | Avg Rating | 1 star % | 5 star % | Positive Sentiment | Complexity Complaints |
|---|---|---|---|---|---|
| Amazon | 2.66 | 52.8% | 34.1% | 40.7% | 5.5% |
| Flipkart | 4.24 | 11.4% | 68.4% | 81.0% | 1.0% |
| Meesho | 4.17 | 17.6% | 74.0% | 79.4% | 1.5% |



## Charts

### Rating distribution

![Rating distribution](rating_dist.png)

Amazon is the only app with more 1-star reviews than 5-star.
Flipkart and Meesho are heavily right-skewed with most reviews at 5 stars.



### Complexity effect and sentiment

![Analysis](analysis.png)

When a review mentions UI friction, ratings drop sharply across all three apps.
Amazon is also the only app where negative sentiment outweighs positive.

| App | Reviews flagged | Avg without complaint | Avg with complaint | Drop |
|---|---|---|---|---|
| Amazon | 273 (5.5%) | 2.73 | 1.46 | **-1.27** |
| Flipkart | 48 (1.0%) | 4.26 | 2.38 | **-1.88** |
| Meesho | 75 (1.5%) | 4.21 | 1.80 | **-2.41** |



### Regression coefficients

![Regression coefficients](coefs.png)

```
Rating ~ complexity_score + is_complex_app + is_tier2 + is_complex_app * is_tier2
```

| Variable | Coef | p-value | |
|---|---|---|---|
| complexity_score | -0.701 | < 0.001 | strongest predictor |
| is_complex_app | -0.682 | < 0.001 | complex apps penalised |
| is_tier2 | -0.504 | 0.019 | significant but small sample |
| complex x tier2 | -0.081 | 0.775 | underpowered — see limitations |

R² = 0.062 &nbsp;&nbsp; N = 15,000 &nbsp;&nbsp; F = 248.9 &nbsp;&nbsp; p < 0.001

Each unit of UI-friction language in a review reduces the predicted rating by 0.70 stars.
Being a complex-type app costs another 0.68 stars on top of that.



## How it works

### Scraping

- Tool: `google-play-scraper`
- Store: Play Store India (`country=IN`)
- Sort: Newest
- Volume: 5,000 reviews per app

### Complexity scoring

Each review gets a net friction score using a weighted lexicon of 40+ terms across
English, Hindi transliteration and Marathi.

- Friction words add to the score — `complicated` (3), `mushkil` (2), `hard to navigate` (3), `samajh nahi` (3), `avghad` (2)
- Ease words subtract from the score — `smooth` (1), `easy` (1), `aasaan` (1), `seamless` (1)
- Net positive score = flagged as a UI complaint

### Language detection

`langdetect` classifies each review:

- English → Tier-1 metro proxy
- Regional Indian languages (Hindi, Marathi, Bengali, Tamil, Telugu, Kannada, Gujarati, Punjabi, Malayalam, Urdu) → Tier-2/3 proxy

### Sentiment

Hybrid model — star rating sets the base label (4-5 stars = positive, 1-2 = negative)
and strong keyword signals can override it for clearly worded reviews.



## Project structure

```
.
├── scraper.py             main pipeline — scrape, NLP, regression, export
├── requirements.txt
├── output/
│   ├── all_reviews.csv
│   ├── amazon_reviews.csv
│   ├── flipkart_reviews.csv
│   ├── meesho_reviews.csv
│   └── summary.json
├── rating_dist.png
├── analysis.png
└── coefs.png
```



## Setup

```bash
pip install -r requirements.txt
```

Or manually:

```bash
pip install google-play-scraper langdetect pandas numpy statsmodels tqdm
```



## Usage

**Scrape fresh data** (needs internet, takes ~15 min):

```bash
python scraper.py
```

This will create the `output/` folder with all CSVs and `summary.json`.

> The `output/` folder already has real scraped data so you can skip this step
> and use the existing files directly.



## Output files

`output/all_reviews.csv` — all 15,000 reviews combined with NLP columns added

| Column | Description |
|---|---|
| app | Amazon / Flipkart / Meesho |
| app_type | complex or simple |
| rating | 1–5 star rating |
| text | review text |
| language | detected language code |
| tier | Tier-1 (Metro) or Tier-2/3 (Regional) |
| sentiment | positive / neutral / negative |
| complexity_score | net friction score (positive = more friction) |
| has_complexity_complaint | 1 if complexity_score > 0 |
| version | app version at time of review |

`output/summary.json` — aggregated stats, tier breakdowns, regression results



## Limitations

**Small Tier-2/3 sample** — only 149 out of 15,000 reviews were confirmed
regional-language. The scraper defaults to `lang='en'` which biases collection
toward English-language metro reviewers, and `langdetect` struggles to classify
very short reviews. This is why the interaction term (complex × tier2) is
underpowered at p = 0.775.

**Confounding factors** — Amazon's low rating reflects delivery failures, customer
service issues and pricing complaints alongside UI friction. The NLP pipeline
isolates the complexity signal but can't fully separate it from other dissatisfiers.



## What I would do next

- Re-scrape with `lang='hi'`, `lang='mr'`, `lang='bn'` etc. to get real Tier-2/3 coverage
  and properly test the interaction hypothesis
- Replace the keyword lexicon with a fine-tuned IndicBERT or MuRIL model for
  higher recall on Tamil, Telugu and Bengali reviews
- Link reviews to specific app versions using the `appVersion` field to build
  a longitudinal view — does adding features over time reduce Tier-2/3 ratings?
- Run a primary survey with the System Usability Scale (SUS) in Tier-2/3 cities
  to validate the language-as-proxy methodology
