import os
import time
import json
import warnings
import pandas as pd
import numpy as np
from tqdm import tqdm
from langdetect import detect, LangDetectException
from google_play_scraper import reviews, Sort
import statsmodels.formula.api as smf

warnings.filterwarnings("ignore")

TARGET = 5000
OUT = "output"
os.makedirs(OUT, exist_ok=True)

APPS = {
    "amazon":   {"id": "in.amazon.mShop.android.shopping", "label": "Amazon",   "type": "complex"},
    "flipkart": {"id": "com.flipkart.android",              "label": "Flipkart", "type": "complex"},
    "meesho":   {"id": "com.meesho.supply",                 "label": "Meesho",   "type": "simple"},
}

# Weighted UI-friction lexicon — English + Hindi transliteration + Marathi
# Positive score means friction language; negative means ease language
FRICTION = {
    "hard to find": 2,  "cant find": 2,       "can't find": 2,
    "where is": 1,      "confusing": 2,        "confused": 2,
    "complicated": 3,   "complex": 2,          "difficult to use": 3,
    "not intuitive": 2, "cluttered": 2,        "too many options": 2,
    "overwhelm": 2,     "overwhelming": 2,     "messy": 1,
    "hard to navigate": 3, "navigation": 1,    "lost": 1,
    "slow": 1,          "lag": 1,              "laggy": 1,
    "crash": 2,         "crashes": 2,          "force close": 2,
    "not working": 2,   "doesn't work": 2,     "glitch": 1,
    "too many ads": 2,  "ads": 1,              "popup": 1,
    "too many steps": 3, "lengthy process": 2, "too complicated": 3,
    "samajh nahi": 3,   "mushkil": 2,          "pareshaan": 2,
    "samajh aata": 1,   "ulta pulta": 2,       "bahut mushkil": 3,
    "kuch samajh": 2,   "complicated hai": 3,  "simple nahi": 2,
    "samajat nahi": 3,  "avghad": 2,
    "गुंतागुंतीचे": 3,      "कठीण": 2,
}

EASE = {
    "easy": 1,          "simple": 1,           "intuitive": 2,
    "user friendly": 2, "easy to use": 2,      "smooth": 1,
    "fast": 1,          "quick": 1,            "simple app": 2,
    "convenient": 1,    "seamless": 1,          "clean": 1,
    "easy to find": 2,  "nice app": 1,
    "aasaan": 1,        "asaan": 1,            "badhiya": 1,
    "accha": 1,         "easy hai": 2,
}

POS_WORDS = {
    "good", "great", "excellent", "amazing", "love", "best", "perfect",
    "awesome", "nice", "superb", "wonderful", "fantastic", "happy",
    "satisfied", "helpful", "fast", "easy", "smooth", "recommend",
    "badhiya", "accha", "shandaar", "mast", "zabardast",
}

NEG_WORDS = {
    "bad", "worst", "terrible", "horrible", "useless", "pathetic",
    "waste", "fraud", "scam", "problem", "issue", "broken", "fail",
    "poor", "disappointing", "disappoint", "hate", "awful", "disgusting",
    "bekar", "bakwas", "kharab", "ghatiya", "faltu",
}

REGIONAL = {"hi", "mr", "bn", "gu", "pa", "te", "ta", "kn", "ml", "ur"}


def friction_score(text):
    if not text:
        return 0.0
    t = text.lower()
    score = sum(w for kw, w in FRICTION.items() if kw in t)
    score -= sum(w for kw, w in EASE.items() if kw in t)
    return score


def get_language(text):
    try:
        lang = detect(text)
        return lang if lang in REGIONAL or lang == "en" else "other"
    except LangDetectException:
        return "unknown"


def get_tier(lang):
    if lang == "en":
        return "Tier-1 (Metro)"
    if lang in REGIONAL:
        return "Tier-2/3 (Regional)"
    return "Unknown"


def get_sentiment(text, rating):
    t = text.lower() if text else ""
    pos_hits = sum(1 for w in POS_WORDS if w in t)
    neg_hits = sum(1 for w in NEG_WORDS if w in t)

    if rating >= 4:
        base = "positive"
    elif rating <= 2:
        base = "negative"
    else:
        base = "neutral"

    if neg_hits > pos_hits + 1:
        return "negative"
    if pos_hits > neg_hits + 1:
        return "positive"
    return base


def scrape(app_id, label, n=5000):
    print(f"\nScraping {label} ({n} reviews)...")
    collected = []
    token = None

    with tqdm(total=n, unit="reviews") as bar:
        while len(collected) < n:
            try:
                batch, token = reviews(
                    app_id, lang="en", country="in",
                    sort=Sort.NEWEST, count=200,
                    continuation_token=token,
                )
                if not batch:
                    break
                collected.extend(batch)
                bar.update(len(batch))
                if token is None:
                    break
                time.sleep(0.5)
            except Exception as e:
                print(f"  Error: {e}. Retrying in 3s...")
                time.sleep(3)
                break

    print(f"  Collected {len(collected)} reviews for {label}")
    return collected[:n]


def process(raw, label, app_type):
    rows = []
    for r in tqdm(raw, desc=f"  Processing {label}", leave=False):
        text    = r.get("content", "") or ""
        rating  = r.get("score", 3)
        version = r.get("appVersion", "unknown")
        thumbs  = r.get("thumbsUpCount", 0)
        lang    = get_language(text)
        tier    = get_tier(lang)
        fs      = friction_score(text)

        rows.append({
            "app":                      label,
            "app_type":                 app_type,
            "rating":                   rating,
            "text":                     text,
            "text_len":                 len(text),
            "language":                 lang,
            "tier":                     tier,
            "sentiment":                get_sentiment(text, rating),
            "complexity_score":         fs,
            "has_complexity_complaint": int(fs > 0),
            "version":                  version,
            "thumbs_up":                thumbs,
            "review_date":              str(r.get("at", "")),
        })
    return pd.DataFrame(rows)


def run_regression(df):
    df = df.copy()
    df["is_complex_app"] = (df["app_type"] == "complex").astype(int)
    df["is_tier2"]       = (df["tier"] == "Tier-2/3 (Regional)").astype(int)

    m1 = smf.ols("rating ~ complexity_score", data=df).fit()
    m2 = smf.ols(
        "rating ~ complexity_score + is_complex_app + is_tier2 + is_complex_app:is_tier2",
        data=df,
    ).fit()

    return {
        "model1_complexity_coef":  round(float(m1.params.get("complexity_score", 0)), 4),
        "model1_r2":               round(float(m1.rsquared), 4),
        "model2_interaction_coef": round(float(m2.params.get("is_complex_app:is_tier2", 0)), 4),
        "model2_interaction_pval": round(float(m2.pvalues.get("is_complex_app:is_tier2", 1)), 4),
        "model2_r2":               round(float(m2.rsquared), 4),
        "complexity_coef":         round(float(m2.params.get("complexity_score", 0)), 4),
        "complex_app_coef":        round(float(m2.params.get("is_complex_app", 0)), 4),
        "tier2_coef":              round(float(m2.params.get("is_tier2", 0)), 4),
    }


def print_advanced_summary(df):
    print("\n" + "="*50)
    print("  APP LEVEL SUMMARY")
    print("="*50)
    
    # 1. Base App Metrics
    for app in df["app"].unique():
        sub = df[df["app"] == app]
        t2  = sub[sub["tier"] == "Tier-2/3 (Regional)"]
        t1  = sub[sub["tier"] == "Tier-1 (Metro)"]
        
        print(f"\n[{app.upper()}]")
        print(f"  Total Reviews:  {len(sub)}")
        print(f"  Avg Rating:     {sub['rating'].mean():.2f}")
        print(f"  Avg Complexity: {sub['complexity_score'].mean():.3f}")
        print(f"  Complexity Pct: {sub['has_complexity_complaint'].mean()*100:.1f}%")
        print(f"  Positive Sent.: {(sub['sentiment'] == 'positive').mean()*100:.1f}%")
        print(f"  Negative Sent.: {(sub['sentiment'] == 'negative').mean()*100:.1f}%")
        print(f"  Tier-2 Users:   {(sub['tier'] == 'Tier-2/3 (Regional)').mean()*100:.1f}%")
        if len(t2): print(f"  Tier-2 Rating:  {t2['rating'].mean():.2f}")
        if len(t1): print(f"  Tier-1 Rating:  {t1['rating'].mean():.2f}")

    # 2. Tier Complexity Table
    print("\n" + "="*50)
    print("  TIER COMPLEXITY TABLE")
    print("="*50)
    tier_cx = (
        df.groupby(["app", "tier"])["has_complexity_complaint"]
        .agg(["mean", "count"])
        .reset_index()
    )
    print(f"{'App':<10} | {'Tier':<20} | {'Count':<6} | {'Complexity Pct':<15}")
    print("-" * 60)
    for _, row in tier_cx.iterrows():
        print(f"{row['app']:<10} | {row['tier']:<20} | {row['count']:<6.0f} | {row['mean']*100:.1f}%")

    # 3. Complexity vs Rating Bins
    print("\n" + "="*50)
    print("  COMPLEXITY IMPACT ON RATING")
    print("="*50)
    df2 = df.copy()
    df2["complexity_bin"] = pd.cut(
        df2["complexity_score"],
        bins=[-10, -1, 0, 1, 2, 5, 20],
        labels=["Very Simple", "Slightly Simple", "Neutral",
                "Slightly Complex", "Complex", "Very Complex"],
    )
    cx_rating = (
        df2.groupby(["app", "complexity_bin"])["rating"]
        .mean()
        .reset_index()
    )
    
    print(f"{'App':<10} | {'Complexity Level':<20} | {'Avg Rating'}")
    print("-" * 50)
    for _, row in cx_rating.dropna().iterrows():
        print(f"{row['app']:<10} | {row['complexity_bin']:<20} | {row['rating']:.2f}")


def main():
    print("=" * 50)
    print("  Digital Divide in E-commerce")
    print("  Play Store NLP Pipeline")
    print("=" * 50)

    frames = []

    for key, meta in APPS.items():
        raw = scrape(meta["id"], meta["label"], TARGET)
        if not raw:
            print(f"  No reviews for {meta['label']}, skipping.")
            continue
        df = process(raw, meta["label"], meta["type"])
        frames.append(df)
        df.to_csv(f"{OUT}/{key}_reviews.csv", index=False)
        print(f"  Saved {OUT}/{key}_reviews.csv")

    if not frames:
        print("No data collected. Check your internet connection and app IDs.")
        return

    master = pd.concat(frames, ignore_index=True)
    master.to_csv(f"{OUT}/all_reviews.csv", index=False)
    print(f"\nMaster dataset: {len(master)} rows  {OUT}/all_reviews.csv")

    reg = run_regression(master)
    print("\nRegression results:")
    for k, v in reg.items():
        print(f"  {k}: {v}")

    print_advanced_summary(master)

if __name__ == "__main__":
    main()

