#!/usr/bin/env python3
"""
Avto.net Scraper - Cloudflare bypass using Playwright
Extracts car listings with full details from search results.
"""

import json
import os
import re
import time
import sys
from datetime import datetime
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PwTimeout


class AvtoScraper:
    """Scrapes avto.net search results using Playwright to bypass Cloudflare."""

    BASE_URL = "https://www.avto.net"
    
    FUEL_ALL = 0
    FUEL_PETROL = 201
    FUEL_DIESEL = 202
    SELLER_ALL = 0
    SELLER_PRIVATE = 1
    SELLER_DEALER = 2

    def __init__(self, config_path=None, headless=True, cloudflare_wait=18):
        self.config = self._load_config(config_path)
        self.headless = headless
        self.cloudflare_wait = cloudflare_wait
        self.results = []
        self._browser = None
        self._context = None
        
    def _load_config(self, config_path):
        if config_path is None:
            script_dir = Path(__file__).parent
            config_path = script_dir / "config.json"
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def _wait_for_page_ready(self, page, max_wait=30):
        """
        Wait for the page to show actual car listing content.
        Returns True if ready, False if still blocked by Cloudflare.
        """
        start = time.time()
        while time.time() - start < max_wait:
            try:
                body_text = page.inner_text('body')
                
                # Check for Cloudflare
                if 'varnostnega preverjanja' in body_text or 'Just a moment' in body_text:
                    time.sleep(1)
                    continue
                
                # Check if cookie wall is the main content (page not loaded yet)
                if 'Odgovorna poraba' in body_text and 'Sprejmi vse' in body_text:
                    # Cookie wall - page has loaded! Just need to accept cookies
                    return True
                
                # Check if we have actual content
                if len(body_text) > 500:
                    return True
                
            except:
                pass
            time.sleep(1)
        
        print(f"  ⚠️  Page not ready after {max_wait}s")
        return False

    def _open_session(self, playwright):
        """Open browser session with anti-detection."""
        self._browser = playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-infobars',
                '--window-size=1920,1080',
            ]
        )
        self._context = self._browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080},
            locale='sl-SI',
            timezone_id='Europe/Ljubljana',
        )
        page = self._context.new_page()
        page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['sl-SI', 'sl', 'en'] });
        """)
        return page

    def _build_search_params(self, **kwargs):
        """Build search parameters dict."""
        return {
            'znamka': kwargs.get('brand', ''),
            'model': kwargs.get('model', ''),
            'cenaMin': kwargs.get('price_min', 0),
            'cenaMax': kwargs.get('price_max', 999999),
            'letnikMin': kwargs.get('year_min', 0),
            'letnikMax': kwargs.get('year_max', 2090),
            'bencin': kwargs.get('fuel_type', 0),
            'kmMin': 0,
            'kmMax': kwargs.get('km_max', 9999999),
            'oblika': 0,
            'ccmMin': 0,
            'ccmMax': 99999,
            'mocMin': 0,
            'mocMax': 999999,
            'kwMin': 0,
            'kwMax': 999,
            'prodajalec': kwargs.get('seller_type', 2),
            'lokacija': kwargs.get('location', 0),
            'zaloga': 10,
            'arhiv': 0,
            'presort': 3,
            'tipsort': 'DESC',
            'stran': 1,
            'KAT': 1010000000,
        }

    def _params_to_querystring(self, params):
        """Convert params dict to URL query string."""
        return '&'.join(f"{k}={v}" for k, v in params.items())

    def _warmup_session(self, page):
        """Visit homepage to establish cookies/session before searching."""
        print(f"  Warming up session on homepage...")
        try:
            page.goto(f"{self.BASE_URL}/", wait_until='domcontentloaded', timeout=30000)
            page.wait_for_timeout(3000)
            
            # Accept cookies
            try:
                accept_btn = page.locator('button:has-text("Sprejmi vse")')
                if accept_btn.count() > 0:
                    accept_btn.first.click()
                    page.wait_for_timeout(1000)
                    print(f"  Cookies accepted")
            except:
                pass
            return True
        except Exception as e:
            print(f"  Homepage warmup: {e}")
            return False

    def scrape_search(self, **kwargs):
        """
        Search avto.net and return all listings.
        Uses a single browser session.
        
        Args:
            brand: Brand name, list of brand names, or '' for all brands
            ...other filters...
        """
        max_pages = kwargs.get('max_pages', 10)
        all_listings = []
        
        brands = kwargs.get('brand', '')
        if isinstance(brands, str):
            brands = [brands] if brands else ['']
        
        # Multiple brands require separate browser sessions due to Cloudflare
        # Each brand search needs a fresh browser to avoid triggering CF challenge
        for brand_idx, brand in enumerate(brands):
            print(f"\n[{datetime.now().strftime('%H:%M:%S')}] === Searching: {brand if brand else 'ALL BRANDS'} (batch {brand_idx+1}/{len(brands)}) ===")
            
            # Open a FRESH browser for each brand to avoid Cloudflare cross-navigation detection
            with sync_playwright() as p:
                page = self._open_session(p)
                
                # Build search URL with ALL filter parameters for this brand
                brand_param = brand if brand else ''
                params = self._build_search_params(**kwargs)
                if brand_param:
                    params['znamka'] = brand_param
                
                search_url = f"{self.BASE_URL}/Ads/results.asp?{self._params_to_querystring(params)}"
                
                print(f"  Loading search URL...")
                try:
                    page.goto(search_url, wait_until='domcontentloaded', timeout=30000)
                except PwTimeout:
                    print(f"  Initial load timeout, still waiting...")
                except Exception as e:
                    print(f"  Navigate error: {e}")
                
                # Wait for page to be ready
                page_ready = self._wait_for_page_ready(page, max_wait=self.cloudflare_wait + 10)
                if page_ready:
                    print(f"  Page loaded successfully")
                else:
                    print(f"  Proceeding despite page load issues...")
                
                # Accept cookies
                for attempt in range(5):
                    try:
                        accept_btn = page.locator('button:has-text("Sprejmi vse")')
                        if accept_btn.count() > 0:
                            accept_btn.first.click()
                            page.wait_for_timeout(1500)
                            print(f"  Cookies accepted")
                            break
                    except:
                        pass
                    page.wait_for_timeout(500)
                
                current_url = page.url
                print(f"  Current URL: {current_url[:100]}...")
                
                if 'error404' in current_url or 'error' in current_url.lower():
                    print(f"  ⚠️  Error page - skipping this brand")
                    continue
                
                # Scrape all pages for this brand
                brand_listings = self._scrape_all_pages(page, brand, max_pages)
                all_listings.extend(brand_listings)
            
            # Small delay between brands
            if brand_idx < len(brands) - 1:
                delay = max(2, self.config.get('scraper', {}).get('request_delay', 2))
                print(f"  Waiting {delay}s before next brand...")
                time.sleep(delay)
        
        # Deduplicate by ID
        seen_ids = set()
        unique_listings = []
        for l in all_listings:
            if l['id'] not in seen_ids:
                seen_ids.add(l['id'])
                unique_listings.append(l)
        
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Done! Scraped {len(unique_listings)} unique listings")
        self.results = unique_listings
        return unique_listings

    def _scrape_all_pages(self, page, brand, max_pages):
        """Scrape all pages of results for the current search."""
        all_listings = []
        seen_ids = set()
        
        for page_num in range(1, max_pages + 1):
            if page_num > 1:
                # Navigate to next page
                # The URL already has search params from the redirect
                current_url = page.url
                base_url = current_url.split('?')[0] if '?' in current_url else current_url
                
                # Build URL with page number
                if '?' in current_url:
                    params_dict = {}
                    qs = current_url.split('?', 1)[1]
                    for pair in qs.split('&'):
                        if '=' in pair:
                            k, v = pair.split('=', 1)
                            params_dict[k] = v
                    params_dict['stran'] = str(page_num)
                    next_url = base_url + '?' + '&'.join(f"{k}={v}" for k, v in params_dict.items())
                else:
                    next_url = current_url + f"?stran={page_num}"
                
                print(f"  Page {page_num}...", end=' ', flush=True)
                try:
                    page.goto(next_url, wait_until='domcontentloaded', timeout=30000)
                    page.wait_for_timeout(3000)
                except Exception as e:
                    print(f"navigation error: {e}")
                    break
            else:
                print(f"  Page {page_num}...", end=' ', flush=True)
                page.wait_for_timeout(2000)  # Let dynamic content settle
            
            # Parse the listings on this page
            html = page.content()
            soup = BeautifulSoup(html, 'html.parser')
            
            # Find listing rows
            listing_rows = soup.select('div.GO-Results-Row')
            
            if not listing_rows:
                # Try alternative selector
                listing_rows = soup.select('div[class*="GO-Results"]')
            
            if not listing_rows:
                # Check if we're even on a valid results page
                body_text = page.inner_text('body')
                if 'ni zadetkov' in body_text.lower() or 'ni oglasov' in body_text.lower():
                    print("no results on this page")
                    break
                elif 'varnostnega preverjanja' in body_text:
                    print("⚠️  Cloudflare re-blocked!")
                    # Wait more
                    page.wait_for_timeout(10000)
                    continue
                else:
                    print("no listings found (page structure may have changed)")
                    # Print first 500 chars to debug
                    print(f"  Content preview: {body_text[:200]}")
                    break
            
            print(f"{len(listing_rows)} listings")
            
            for row in listing_rows:
                listing = self._parse_listing(row)
                if listing and listing['id'] not in seen_ids:
                    seen_ids.add(listing['id'])
                    all_listings.append(listing)
            
            # Check if "Naprej" (Next) button exists and is clickable
            if not self._has_next_page(page):
                print(f"  No more pages")
                break
            
            # Rate limiting delay
            delay = self.config.get('scraper', {}).get('request_delay', 1)
            if delay > 0:
                time.sleep(delay)
        
        return all_listings

    def _has_next_page(self, page):
        """Check if there's a next page available."""
        try:
            naprej = page.query_selector('a:has-text("Naprej")')
            if not naprej:
                return False
            # Check if it's visible and not disabled
            if not naprej.is_visible():
                return False
            href = naprej.get_attribute('href') or ''
            if 'javascript' in href.lower() or not href:
                return False
            return True
        except:
            return False

    def _parse_listing(self, row):
        """Parse a single car listing row into structured data."""
        try:
            # Ad ID from the detail link
            link_tag = row.find('a', href=lambda h: h and 'details.asp?id=' in (h or ''))
            if not link_tag:
                return None
            
            href = link_tag.get('href', '')
            id_match = re.search(r'id=(\d+)', href)
            if not id_match:
                return None
            
            ad_id = id_match.group(1)
            
            # Title
            title_div = row.find('div', class_=re.compile(r'GO-Results-Naziv'))
            title = title_div.get_text(strip=True) if title_div else ''
            
            # Parse brand and model from title
            brand = ''
            model = ''
            if title:
                parts = title.split(' ', 1)
                if len(parts) > 0:
                    brand = parts[0].strip()
                if len(parts) > 1:
                    model = parts[1].strip()
            
            # Detail URL
            detail_url = f"{self.BASE_URL}/Ads/details.asp?id={ad_id}"
            
            # Extract text
            full_text = row.get_text(separator='\n')
            lines = [l.strip() for l in full_text.split('\n') if l.strip()]
            
            # Price from price container
            price = 0
            price_div = row.find('div', class_=lambda c: c and 'GO-Results-Top-Price-TXT-Regular' in str(c).split() if c else False)
            if price_div:
                price_text = price_div.get_text(strip=True)
                # Extract digits only (remove dots, spaces, euro sign)
                digits = re.sub(r'[^\d]', '', price_text)
                if digits:
                    try:
                        price = int(digits)
                    except:
                        pass
            
            if price == 0:
                # Fallback: search full text for price
                price_match = re.search(r'(\d[\d.]*)\s*[€€]', full_text)
                if price_match:
                    price_str = price_match.group(1).replace('.', '')
                    try:
                        price = int(price_str)
                    except:
                        pass
            
            # Extract details from the tables inside the listing
            year = 0
            km = 0
            fuel = ''
            transmission = ''
            engine = ''
            
            # Parse from table rows where label column has the keyword and value column has the data
            tables = row.find_all('table')
            for table in tables:
                for tr in table.find_all('tr'):
                    tds = tr.find_all('td')
                    if len(tds) >= 2:
                        label = tds[0].get_text(strip=True).lower()
                        value = tds[1].get_text(strip=True)
                        
                        if 'registracija' in label:
                            ym = re.search(r'(\d{4})', value)
                            if ym:
                                year = int(ym.group(1))
                        elif 'prevoženih' in label:
                            km_match = re.search(r'([\d.]+)\s*km', value)
                            if km_match:
                                km = int(km_match.group(1).replace('.', ''))
                        elif 'gorivo' in label:
                            fuel = value
                        elif 'menjalnik' in label:
                            transmission = value
                        elif 'motor' in label and 'ccm' in value:
                            engine = value
            
            # Image URL
            img_tag = row.find('img')
            img_url = img_tag.get('src', '') if img_tag else ''
            
            # Check if TOP PONUDBA (featured ad from dealer)
            is_top = bool(row.find(string=re.compile(r'TOP PONUDBA')))
            
            # Check if private seller (fizična oseba)
            is_private = 'fizična' in full_text.lower() and 'oseba' in full_text.lower()
            
            return {
                'id': ad_id,
                'title': title,
                'brand': brand,
                'model': model,
                'price': price,
                'year': year,
                'km': km,
                'fuel': fuel,
                'transmission': transmission,
                'engine': engine,
                'img_url': img_url,
                'detail_url': detail_url,
                'is_top_ponudba': is_top,
                'is_private': is_private,
                'scraped_at': datetime.now().isoformat(),
                'source': 'avto.net',
            }
        except Exception as e:
            return None


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Avto.net Car Scraper')
    parser.add_argument('--brand', '-b', default='', help='Brand name')
    parser.add_argument('--price-min', type=int, default=500, help='Min price (EUR)')
    parser.add_argument('--price-max', type=int, default=5000, help='Max price (EUR)')
    parser.add_argument('--year-min', type=int, default=2005, help='Min year')
    parser.add_argument('--year-max', type=int, default=2025, help='Max year')
    parser.add_argument('--km-max', type=int, default=250000, help='Max km')
    parser.add_argument('--pages', type=int, default=5, help='Max pages')
    parser.add_argument('--output', '-o', default='', help='Output file (JSON)')
    parser.add_argument('--visible', action='store_true', help='Show browser')
    
    args = parser.parse_args()
    
    scraper = AvtoScraper(headless=not args.visible)
    listings = scraper.scrape_search(
        brand=args.brand,
        price_min=args.price_min,
        price_max=args.price_max,
        year_min=args.year_min,
        year_max=args.year_max,
        km_max=args.km_max,
        max_pages=args.pages,
    )
    
    print(f"\n{'='*60}")
    print(f"Found {len(listings)} cars")
    print(f"{'='*60}")
    
    for car in listings[:10]:
        print(f"\n  {car['title']}")
        print(f"  Price: {car['price']}€ | Year: {car['year']} | Km: {car['km']:,}")
        print(f"  Fuel: {car['fuel']} | Trans: {car['transmission']}")
        print(f"  Engine: {car['engine']}")
        print(f"  Link: {car['detail_url']}")
    
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(listings, f, ensure_ascii=False, indent=2)
        print(f"\nSaved {len(listings)} results to {args.output}")


if __name__ == '__main__':
    main()
