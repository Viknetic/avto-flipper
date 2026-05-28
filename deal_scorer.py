#!/usr/bin/env python3
"""
Deal Scorer - Identifies the best car flipping opportunities.
Rates cars on a 0-100 scale based on profit potential.
"""

import json
import re
from pathlib import Path
from datetime import datetime, timedelta


class DealScorer:
    """Scores car listings by flipping potential."""

    def __init__(self, config_path=None):
        if config_path is None:
            config_path = Path(__file__).parent / "config.json"
        with open(config_path, 'r', encoding='utf-8') as f:
            self.config = json.load(f)
        
        deal_cfg = self.config.get('deal_scoring', {})
        self.weights = deal_cfg.get('weights', {})
        self.popular_brands = [b.lower() for b in deal_cfg.get('popular_brands', [])]
        self.high_margin_models = deal_cfg.get('high_margin_models', {})
        self.min_score = deal_cfg.get('min_score', 30)

    def score_listing(self, car):
        """Score a single car listing on flipping potential (0-100)."""
        score = 0.0
        reasons = []

        # 1. Price score (lower = better for flipping)
        price = car.get('price', 0)
        if 0 < price < 50000:
            # Sweet spots for flipping budgets
            if price <= 1000:
                price_score = 95
                reasons.append("Under €1000 - super cheap entry")
            elif price <= 2000:
                price_score = 85
                reasons.append("€1000-2000 - good budget range")
            elif price <= 3000:
                price_score = 75
                reasons.append("€2000-3000 - decent budget")
            elif price <= 5000:
                price_score = 65
                reasons.append("€3000-5000 - mid range")
            elif price <= 8000:
                price_score = 50
                reasons.append("€5000-8000 - higher investment")
            elif price <= 12000:
                price_score = 35
                reasons.append("€8000-12000 - need good margin")
            else:
                price_score = 20
                reasons.append("€12k+ - high risk for flipping")
            
            score += price_score * self.weights.get('price_weight', 0.30)

        # 2. Km score (lower km = better)
        km = car.get('km', 0)
        if km > 0:
            if km <= 50000:
                km_score = 90
                reasons.append("Low km (under 50k)")
            elif km <= 100000:
                km_score = 75
                reasons.append("Moderate km (50-100k)")
            elif km <= 150000:
                km_score = 60
                reasons.append("Average km (100-150k)")
            elif km <= 200000:
                km_score = 40
                reasons.append("Higher km (150-200k)")
            elif km <= 250000:
                km_score = 25
                reasons.append("High km (200-250k)")
            else:
                km_score = 10
                reasons.append("Very high km (250k+)")
            
            score += km_score * self.weights.get('km_weight', 0.20)

        # 3. Year score (newer is generally better for resale)
        year = car.get('year', 0)
        current_year = datetime.now().year
        if year > 2000:
            age = current_year - year
            if age <= 3:
                year_score = 90
                reasons.append("Nearly new (0-3 years old)")
            elif age <= 7:
                year_score = 75
                reasons.append("Good age (4-7 years)")
            elif age <= 10:
                year_score = 60
                reasons.append("Mid age (8-10 years)")
            elif age <= 15:
                year_score = 45
                reasons.append("Older (11-15 years)")
            elif age <= 20:
                year_score = 25
                reasons.append("Old (16-20 years)")
            else:
                year_score = 10
                reasons.append("Vintage (20+ years)")
            
            score += year_score * self.weights.get('year_weight', 0.15)

        # 4. Brand popularity score (popular brands = easier to resell)
        brand = car.get('brand', '').lower()
        if brand in self.popular_brands:
            brand_pop = self.popular_brands.index(brand)
            # Earlier in the list = more popular
            brand_score = max(30, 100 - (brand_pop * 5))
            score += brand_score * self.weights.get('brand_popularity', 0.15)
            
            # Bonus for specific high-margin models
            for popular_brand, models in self.high_margin_models.items():
                if brand == popular_brand.lower():
                    car_model = car.get('model', '').lower()
                    for m in models:
                        if m.lower() in car_model:
                            score += 10  # Model bonus
                            reasons.append(f"High-demand model: {m}")
                            break
        else:
            # Unknown brands score lower
            brand_score = 20
            score += brand_score * self.weights.get('brand_popularity', 0.15)

        # 5. Seller type score (private sellers = more negotiation room)
        seller_type = car.get('seller_type', '')
        is_private = car.get('is_private', False)
        
        if is_private:
            score += 100 * self.weights.get('private_seller', 0.10)
            reasons.append("Private seller - negotiable")
        
        # 6. Fresh listing bonus
        scraped_at = car.get('scraped_at', '')
        if scraped_at:
            try:
                scraped_dt = datetime.fromisoformat(scraped_at)
                if datetime.now() - scraped_dt < timedelta(hours=6):
                    score += 100 * self.weights.get('fresh_listing', 0.10)
                    reasons.append("Fresh listing")
            except:
                pass

        # 7. Bonus: Petrol cars in budget range
        fuel = car.get('fuel', '').lower()
        if 'bencin' in fuel and price and price < 5000:
            score += 5
            reasons.append("Petrol - cheaper to maintain")
        elif 'diesel' in fuel and price and price > 5000:
            score += 3
            reasons.append("Diesel - good for highway cars")

        # 8. Bonus: Automatic transmission (higher demand)
        trans = car.get('transmission', '').lower()
        if 'avtomatski' in trans:
            score += 5
            reasons.append("Automatic - higher demand")

        # Normalize to 0-100
        final_score = min(100, max(0, score))
        
        return {
            'score': round(final_score, 1),
            'reasons': reasons,
            'car': car
        }

    def find_deals(self, listings, max_results=None):
        """Score all listings and return sorted deals."""
        if max_results is None:
            max_results = self.config.get('deal_scoring', {}).get('max_results', 50)
        
        scored = [self.score_listing(c) for c in listings]
        scored.sort(key=lambda x: x['score'], reverse=True)
        
        deals = [s for s in scored if s['score'] >= self.min_score]
        return deals[:max_results]


class SeenAdsTracker:
    """Tracks previously seen ads to detect new deals."""

    def __init__(self, filepath=None):
        if filepath is None:
            filepath = Path(__file__).parent / "data" / "seen_ads.json"
        self.filepath = Path(filepath)
        self.filepath.parent.mkdir(parents=True, exist_ok=True)
        self.seen = self._load()

    def _load(self):
        if self.filepath.exists():
            with open(self.filepath, 'r') as f:
                return json.load(f)
        return {}

    def _save(self):
        with open(self.filepath, 'w') as f:
            json.dump(self.seen, f)

    def is_new(self, ad_id):
        """Check if ad ID hasn't been seen before."""
        return str(ad_id) not in self.seen

    def mark_seen(self, ad_id, car_data=None):
        """Mark an ad as seen with timestamp."""
        self.seen[str(ad_id)] = {
            'first_seen': datetime.now().isoformat(),
            'title': car_data.get('title', '') if car_data else '',
        }
        self._save()

    def get_new_deals(self, scored_deals):
        """Filter to only new deals not seen before."""
        new_deals = []
        for deal in scored_deals:
            car = deal['car']
            ad_id = car.get('id', '')
            if self.is_new(ad_id):
                new_deals.append(deal)
                self.mark_seen(ad_id, car)
        return new_deals

    def cleanup_old(self, days=30):
        """Remove ad IDs older than X days."""
        cutoff = datetime.now() - timedelta(days=days)
        to_delete = []
        for ad_id, data in self.seen.items():
            first_seen = data.get('first_seen', '')
            if first_seen:
                try:
                    if datetime.fromisoformat(first_seen) < cutoff:
                        to_delete.append(ad_id)
                except:
                    pass
        for ad_id in to_delete:
            del self.seen[ad_id]
        if to_delete:
            self._save()
        return len(to_delete)


def format_deal_text(deal, index=0):
    """Format a scored deal for display or email."""
    car = deal['car']
    score = deal['score']
    reasons = deal['reasons']
    
    # Price tag
    stars = '⭐' * min(5, max(1, int(score / 20)))
    
    text = (
        f"\n{stars} DEAL #{index + 1} (Score: {score:.0f}/100) {stars}\n"
        f"  {car.get('title', 'N/A')}\n"
        f"  💰 {car.get('price', 0):,} €  "
        f"📅 {car.get('year', 'N/A')}  "
        f"📍 {car.get('km', 0):,} km\n"
        f"  ⛽ {car.get('fuel', 'N/A')}  "
        f"⚙ {car.get('transmission', 'N/A')}\n"
        f"  🔗 {car.get('detail_url', '')}\n"
    )
    
    if reasons:
        text += f"  ✅ Why: {', '.join(reasons[:4])}\n"
    
    return text


def main():
    """Test the deal scorer."""
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description='Score scraped listings for deals')
    parser.add_argument('input_file', help='JSON file with listings from scraper')
    parser.add_argument('--min-score', type=int, default=30, help='Minimum deal score')
    parser.add_argument('--output', '-o', help='Output file for scored deals')
    
    args = parser.parse_args()
    
    with open(args.input_file, 'r', encoding='utf-8') as f:
        listings = json.load(f)
    
    scorer = DealScorer()
    scorer.min_score = args.min_score
    
    deals = scorer.find_deals(listings)
    
    print(f"\n{'='*70}")
    print(f"  TOP DEALS from {len(listings)} listings")
    print(f"{'='*70}")
    
    for i, deal in enumerate(deals[:20]):
        print(format_deal_text(deal, i))
    
    print(f"\nFound {len(deals)} deals above score {args.min_score}")
    
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(deals, f, ensure_ascii=False, indent=2)
        print(f"Saved deals to {args.output}")


if __name__ == '__main__':
    main()
