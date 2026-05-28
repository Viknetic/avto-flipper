# 🚗 Avto Flipper — avto.net Deal Finder

Scrapes **avto.net** for cars, scores them by **flipping potential**, and emails you the best deals. Built for car flippers in Slovenia.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt
python -m playwright install chromium

# Basic search (popular brands, up to €5000, 2010+)
python run.py

# Set your budget
python run.py --budget-max 3000

# All brands (slower but comprehensive)
python run.py --brand ""

# Private sellers only
python run.py --private-only

# Specific brand + model
python run.py --brand "Volkswagen" --budget-max 5000

# Show browser (for debugging)
python run.py --visible
```

## Usage Examples

### Quick scan with defaults
```bash
python run.py
```
Searches popular brands (VW, Škoda, Renault, Opel, Ford...) with budget €500-€5000, year 2010+, km <250k.

### Set your exact budget
```bash
# I have €3000 to spend
python run.py --budget-max 3000

# I have between €1000 and €4000
python run.py --budget-min 1000 --budget-max 4000
```

### Filter by year and km
```bash
# Only 2015+ cars
python run.py --year-min 2015 --budget-max 5000

# Low km only
python run.py --km-max 150000 --budget-max 4000

# Newer cars
python run.py --year-min 2018 --km-max 100000 --budget-max 8000
```

### Brand shortcuts
```bash
--brand popular    # VW, Škoda, Renault, Opel, Ford, Peugeot, Citroën, Dacia, Toyota, Hyundai, Kia, Fiat, Seat
--brand german     # VW, Audi, BMW, Mercedes, Opel
--brand premium    # Audi, BMW, Mercedes, Volvo
--brand economy    # Dacia, Hyundai, Kia, Suzuki, Toyota
--brand french     # Renault, Peugeot, Citroën
--brand ""         # ALL brands (takes longer)
--brand "Audi,BMW" # Custom list
```

### Search by seller type
```bash
python run.py --private-only              # Only private sellers (best for flipping)
python run.py --seller dealer             # Only dealers
python run.py --seller both               # Both (default)
```

### Fuel type
```bash
python run.py --fuel petrol    # Petrol only
python run.py --fuel diesel    # Diesel only
```

## Watch Mode (Email Alerts)

For **real-time monitoring**, set up email and run watch mode:

### 1. Configure email
```bash
python run.py --setup-email
```
You'll be prompted for SMTP settings. For Gmail, create an **App Password** at https://myaccount.google.com/apppasswords

### 2. Send test email
```bash
python run.py --test-email
```

### 3. Run watch mode (one-time check)
```bash
python run.py --watch --budget-max 5000
```

### 4. Set up recurring checks
```bash
python run.py --setup-cron --budget-max 5000
```
This creates a Windows Task Scheduler XML or crontab entry to run every hour.

## Deal Scoring

The script scores cars 0-100 based on:
- **Price** (30%) — Lower = better for flipping
- **Km** (20%) — Lower km = easier resell
- **Year** (15%) — Newer = bigger buyer pool
- **Brand popularity** (15%) — Popular brands = faster sale
- **Private seller** (10%) — More negotiation room
- **Fresh listing** (10%) — Less competition

Top models for each brand get bonus points (Golf, Clio, Octavia, etc.)

## Output

Results are saved to `data/deals_TIMESTAMP.json`. Scored deals include:
- Title, price, year, km, fuel, transmission
- Deal score (0-100) with explanations
- Link to avto.net listing
- Timestamp when scraped

## Project Structure

```
avto-flipper/
├── run.py              # Main entry point
├── scraper.py          # Playwright-based avto.net scraper
├── deal_scorer.py      # Deal scoring algorithm
├── email_notifier.py   # Email alert system
├── config.json         # Configuration
├── requirements.txt    
├── data/               # Saved results
│   ├── seen_ads.json   # Already-seen ad tracker
│   └── deals_*.json    # Scraped deals
└── logs/               # Run logs
```

## How It Works

1. Opens a headless Chromium browser (Playwright)
2. Navigates directly to avto.net search results with your filters
3. Waits for Cloudflare JS challenge (~2-5 seconds on first try)
4. Accepts cookie consent 
5. Parses all listing rows (48 per page)
6. Scores each car by flipping potential
7. Saves results, optionally sends email

**Anti-bot bypass**: Goes directly to search URLs (no homepage warmup), uses fresh browser per brand, mimics real browser with proper headers.

## Troubleshooting

**"No listings found"** → Try wider search (higher budget, older years, all brands)

**"Cloudflare re-blocked"** → Wait a minute between runs. The site has rate limiting.

**Email won't send** → For Gmail, you MUST use an App Password, not your regular password.

**Slow for all brands** → Use `--brand popular` instead of searching all 60+ brands.
