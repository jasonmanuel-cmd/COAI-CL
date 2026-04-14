# COAI Lead Scraper v4.0 — Setup Guide
**Chaotically Organized AI | Jason Robert Manuel | Bakersfield, CA 661**

---

## FILES IN THIS PACKAGE

| File | Purpose |
|---|---|
| `coai_lead_scraper.py` | Main scraper engine + Flask API + scheduler |
| `coai_dashboard.html` | Futuristic live UI (open in browser) |
| `requirements.txt` | Python package list |
| `google_credentials.json` | YOU provide — Google Sheets API key |

---

## STEP 1 — Install Python Packages

```bash
pip install -r requirements.txt
```

Or manually:
```bash
pip install requests beautifulsoup4 gspread oauth2client flask schedule pytz urllib3
```

---

## STEP 2 — Google Sheets API (One-Time Setup)

### A) Create Google Cloud Project
1. Go to: https://console.cloud.google.com
2. **New Project** → name it `COAI-Scraper`
3. Enable both APIs:
   - **Google Sheets API**
   - **Google Drive API**

### B) Create Service Account
1. **IAM & Admin → Service Accounts → Create**
2. Name: `coai-scraper` → **Create → Done**
3. Click the account → **Keys → Add Key → JSON**
4. Download → rename to `google_credentials.json`
5. Put it in the same folder as `coai_lead_scraper.py`

### C) Share Your Sheet
1. Create a Google Sheet named exactly: **`COAI_Leads`**
2. Open `google_credentials.json`, copy the `"client_email"` value
3. Share the sheet with that email → **Editor** access

---

## STEP 3 — Run the Scraper

```bash
python3 coai_lead_scraper.py
```

On startup it will:
1. **Build free proxy pool** (~60 seconds, fetches + validates proxies)
2. **Start Flask API** at `http://localhost:5000`
3. **Start timezone scheduler** (waits for 7am in each region)

---

## STEP 4 — Open the Dashboard

1. Open `coai_dashboard.html` in **Chrome or Firefox**
2. Dashboard auto-connects to the scraper API at `http://localhost:5000`
3. Click **▶ Start Full Run** to run immediately, or let the scheduler fire at 7am

---

## HOW THE 7AM TIMEZONE SCHEDULE WORKS

The scraper fires for each US region at **7:00 AM local time**:

| Region | Local Time | ET Equivalent | Cities |
|---|---|---|---|
| **Eastern** | 7:00 AM ET | 7:00 AM | NY, FL, GA, NC, VA, PA, etc. |
| **Central** | 7:00 AM CT | 8:00 AM ET | TX, IL, TN, MO, MN, etc. |
| **Mountain** | 7:00 AM MT | 9:00 AM ET | CO, AZ, UT, NM, NV, etc. |
| **Pacific** | 7:00 AM PT | 10:00 AM ET | CA, WA, OR |

This hits each market right when people are posting **fresh morning listings** — maximum lead freshness.

---

## FREE PROXY SYSTEM

The scraper automatically fetches free proxies from 4 public sources:
- `proxyscrape.com` API
- TheSpeedX proxy list (GitHub)
- clarketm proxy list (GitHub)
- ShiftyTR proxy list (GitHub)

It then validates up to 30 working proxies before starting. **No cost, no setup required.**

> **Want better proxies?** Add paid residential proxies to the `PROXIES` list at the top of `coai_lead_scraper.py`:
> ```python
> PROXIES = [
>     "http://user:pass@proxy1_ip:port",
> ]
> ```
> Recommended: **Webshare.io** (~$5/mo) or **Bright Data** (~$30/mo)

---

## ANTI-BAN LAYERS (6 Active)

| Layer | What It Does |
|---|---|
| 1. Browser Headers | Full Chrome/Firefox fingerprint, not just User-Agent |
| 2. Persistent Sessions | Cookie handling per thread, looks like real browser |
| 3. Exponential Backoff | Waits 5→10→20s on 429 rate limits, retries cleanly |
| 4. Block Detection | Detects CAPTCHA/block pages, skips city via circuit breaker |
| 5. Proxy Rotation | Rotates free proxies, removes dead ones automatically |
| 6. Jitter + Shuffle | Gaussian random delays, shuffled city+keyword order |

---

## KEYWORDS TARGETED (20)

`website repair` · `need SEO` · `web help` · `Google ranking` · `AEO` · `website design` · `need a website` · `digital marketing help` · `website not showing up` · `Google Maps listing` · `local SEO` · `website update` · `GEO optimization` · `online presence` · `web traffic` · `website broken` · `search engine optimization` · `website builder help` · `Google Business Profile` · `rank on Google`

**To add more:** Open `coai_lead_scraper.py`, find `KEYWORDS = [` and add your terms.

---

## DASHBOARD FEATURES

- **Live US heatmap** — states color-coded by lead volume (green → amber → red)
- **4 stat cards** — Total Leads, Tasks Done, Active Proxies, Blocked Cities
- **Region timeline** — shows which timezone is actively being scraped
- **Live log terminal** — real-time feed of every scraper action
- **Recent leads table** — latest 20 leads with direct links
- **Progress bar** — task completion % across the full run
- **Start / Stop / Refresh Proxies / Export JSON** buttons

---

## PLATFORMS SCRAPED

| Platform | Sections |
|---|---|
| Craigslist (220 cities) | Computer Gigs, Web Services, Business/Ops |
| Reddit | r/forhire, r/entrepreneur, r/smallbusiness, r/startups, r/SEO, r/digital_marketing, r/webdev, r/juststart |

---

## GOOGLE SHEET COLUMNS

| Column | Description |
|---|---|
| Date Scraped | Auto timestamp |
| Platform | Craigslist city or Reddit sub |
| Title | Post title (links in dashboard) |
| URL | Direct link to post |
| Snippet | First 250 chars of post |
| Keyword Hit | Which keyword matched |
| City | Market city |
| State | Two-letter state code |
| Region | Eastern / Central / Mountain / Pacific |
| Posted Date | When they posted |
| Status | **YOU fill:** New / Follow Up / Contacted / Closed |
| Notes | **YOU fill:** anything you want |

---

## TROUBLESHOOTING

**"Cannot reach API"** in dashboard
→ Make sure `coai_lead_scraper.py` is running first, then open the HTML.

**"google_credentials.json not found"**
→ Follow Step 2 above. File must be in the same folder as the script.

**Craigslist blocking frequently**
→ Increase `DELAY_MIN` and `DELAY_MAX` at the top of the script, or add paid proxies.

**No leads found**
→ Craigslist may have updated their HTML. The selector `li.cl-search-result` may need updating.

**Proxy pool stays at 0**
→ Free proxy sources may be down. Script still works without proxies, just on your real IP.

---

*Built for Chaotically Organized AI, LLC — Bakersfield, CA 661*
*Jason Robert Manuel, CEO*
