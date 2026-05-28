#!/usr/bin/env python3
"""
Avto Flipper - Main entry point.
Scrapes avto.net for cars, scores them by flipping potential,
and sends alerts for the best deals.

Usage:
  python run.py                          # Run with config defaults
  python run.py --budget 5000            # Set max budget
  python run.py --year-min 2010 --year-max 2020
  python run.py --brand "Volkswagen" --model "Golf"
  python run.py --private-only           # Only private sellers
  python run.py --watch                  # Run in background + email alerts
  python run.py --setup-cron             # Schedule recurring checks
"""

import argparse
import json
import os
import sys
import logging
from pathlib import Path
from datetime import datetime

# Ensure project root is in path
PROJECT_DIR = Path(__file__).parent
sys.path.insert(0, str(PROJECT_DIR))

from scraper import AvtoScraper
from deal_scorer import DealScorer, SeenAdsTracker, format_deal_text
from email_notifier import EmailNotifier


# Brand shortcuts for quick selection
BRAND_GROUPS = {
    'popular': ['Volkswagen', 'Škoda', 'Renault', 'Opel', 'Ford', 'Peugeot', 
                'Citroën', 'Dacia', 'Toyota', 'Hyundai', 'Kia', 'Fiat', 'Seat'],
    'premium': ['Audi', 'BMW', 'Mercedes-Benz', 'Volvo', 'Lexus'],
    'german': ['Volkswagen', 'Audi', 'BMW', 'Mercedes-Benz', 'Opel'],
    'french': ['Renault', 'Peugeot', 'Citroën'],
    'economy': ['Dacia', 'Hyundai', 'Kia', 'Suzuki', 'Toyota'],
}

FUEL_MAP = {
    'all': 0, 'petrol': 201, 'bencin': 201,
    'diesel': 202, 'hybrid': 205, 'electric': 206,
}

SELLER_MAP = {
    'all': 0, 'both': 0,
    'private': 1, 'fizična': 1, 'fizicna': 1,
    'dealer': 2, 'trgovec': 2,
}


def setup_logging():
    """Configure logging."""
    log_dir = PROJECT_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"avto_flipper_{datetime.now().strftime('%Y%m%d')}.log"
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )


def load_config():
    """Load configuration from config.json."""
    config_path = PROJECT_DIR / "config.json"
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_config(config):
    """Save configuration to config.json."""
    config_path = PROJECT_DIR / "config.json"
    with open(config_path, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def parse_brands(brand_arg):
    """Parse brand argument, supporting shortcuts and comma-separated lists."""
    if not brand_arg or brand_arg.lower() in ('all', 'vse', ''):
        return ['']
    
    if brand_arg.lower() in BRAND_GROUPS:
        return BRAND_GROUPS[brand_arg.lower()]
    
    return [b.strip() for b in brand_arg.split(',')]


def run_scraper(args, config, logger):
    """Run the scraper once with given parameters and return listings."""
    brands_to_search = parse_brands(args.brand)
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Brands: {brands_to_search if brands_to_search[0] else 'ALL'}")
    logger.info(f"Budget: €{args.budget_min}-{args.budget_max}")
    logger.info(f"Year: {args.year_min}-{args.year_max} | Max km: {args.km_max:,}")
    logger.info(f"{'='*60}")
    
    seller_code = SELLER_MAP.get(args.seller.lower(), 2)
    fuel_code = FUEL_MAP.get(args.fuel.lower(), 0)
    
    scraper = AvtoScraper(
        config_path=str(PROJECT_DIR / "config.json"),
        headless=not args.visible,
        cloudflare_wait=args.cloudflare_wait,
    )
    
    # Scraper handles multiple brands in a single session
    all_listings = scraper.scrape_search(
        brand=brands_to_search if brands_to_search != [''] else '',
        price_min=args.budget_min,
        price_max=args.budget_max,
        year_min=args.year_min,
        year_max=args.year_max,
        km_max=args.km_max,
        fuel_type=fuel_code,
        seller_type=seller_code,
        max_pages=args.pages,
    )
    
    return all_listings


def interactive_search(args, config, logger):
    """Run interactive search with deal scoring and display."""
    unique_listings = run_scraper(args, config, logger)
    
    logger.info(f"\nTotal unique listings: {len(unique_listings)}")
    
    if not unique_listings:
        logger.warning("No listings found. Try expanding your search criteria.")
        return []
    
    # Score and find deals
    scorer = DealScorer(str(PROJECT_DIR / "config.json"))
    
    if args.min_score:
        scorer.min_score = args.min_score
    
    deals = scorer.find_deals(unique_listings, max_results=args.max_results)
    
    # Print results
    print("\n" + "="*70)
    print(f"  🚗 TOP DEALS — {len(deals)} found from {len(unique_listings)} listings")
    print(f"  Budget: €{args.budget_min}-{args.budget_max}")
    print("="*70)
    
    for i, deal in enumerate(deals[:args.show]):
        print(format_deal_text(deal, i))
    
    # Summary stats
    if deals:
        avg_price = sum(d['car'].get('price', 0) for d in deals) / len(deals)
        avg_km = sum(d['car'].get('km', 0) for d in deals) / len(deals)
        avg_score = sum(d['score'] for d in deals) / len(deals)
        
        print(f"\n📊 Summary:")
        print(f"   Avg deal price: {avg_price:,.0f} €")
        print(f"   Avg km: {avg_km:,.0f} km")
        print(f"   Avg score: {avg_score:.1f}/100")
    
    return deals


def run_watch(args, config, logger):
    """Watch mode - scrape, find new deals, send email alerts."""
    logger.info("=== WATCH MODE ===")
    
    unique_listings = run_scraper(args, config, logger)
    
    logger.info(f"Total listings: {len(unique_listings)}")
    
    if not unique_listings:
        logger.info("No listings found.")
        return {'found': 0, 'new': 0, 'sent': False}
    
    # Score
    scorer = DealScorer(str(PROJECT_DIR / "config.json"))
    if args.min_score:
        scorer.min_score = args.min_score
    
    deals = scorer.find_deals(unique_listings, max_results=50)
    
    # Filter to new deals only
    tracker = SeenAdsTracker(str(PROJECT_DIR / "data" / "seen_ads.json"))
    new_deals = tracker.get_new_deals(deals)
    
    logger.info(f"Deals found: {len(deals)}, New deals: {len(new_deals)}")
    
    # Save results
    output_dir = PROJECT_DIR / "data"
    output_dir.mkdir(exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = output_dir / f"deals_{timestamp}.json"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(new_deals, f, ensure_ascii=False, indent=2)
    
    # Send email if new deals found
    email_sent = False
    if new_deals:
        search_summary = f"€{args.budget_min}-{args.budget_max}, {args.year_min}-{args.year_max}, <{args.km_max:,}km"
        
        notifier = EmailNotifier(str(PROJECT_DIR / "config.json"))
        email_sent = notifier.send_deal_alert(new_deals, search_summary)
        
        if email_sent:
            logger.info(f"✅ Email alert sent with {len(new_deals)} new deals!")
        
        # Also print to console
        print("\n" + "="*70)
        print(f"  🚗 NEW DEALS — {len(new_deals)} found!")
        print("="*70)
        for i, deal in enumerate(new_deals[:10]):
            print(format_deal_text(deal, i))
    
    return {
        'found': len(deals),
        'new': len(new_deals),
        'sent': email_sent,
        'file': str(output_file),
    }


def setup_cron_job(args, config):
    """Set up a recurring cron job via system scheduler."""
    
    # Build the command to run watch mode
    python = sys.executable
    script = str(PROJECT_DIR / "run.py")
    
    cmd_parts = [
        python, script, '--watch',
        f'--budget-min {args.budget_min}',
        f'--budget-max {args.budget_max}',
        f'--year-min {args.year_min}',
        f'--year-max {args.year_max}',
        f'--km-max {args.km_max}',
        f'--seller {args.seller}',
        f'--brand "{args.brand}"',
        f'--pages {args.pages}',
    ]
    if args.min_score:
        cmd_parts.append(f'--min-score {args.min_score}')
    
    full_cmd = ' '.join(cmd_parts)
    
    print(f"\n{'='*60}")
    print(f"  CRON JOB SETUP")
    print(f"{'='*60}")
    print(f"\nCommand to run:")
    print(f"  {full_cmd}")
    print()
    
    # Windows Task Scheduler
    if os.name == 'nt':
        task_name = "AvtoFlipper"
        xml_path = PROJECT_DIR / f"{task_name}.xml"
        
        # Create a task XML for Windows Task Scheduler
        task_xml = f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Avto.net Car Flipper - checks for new deals every hour</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <Repetition>
        <Interval>PT1H</Interval>
        <Duration>P1D</Duration>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
      <StartBoundary>{datetime.now().strftime('%Y-%m-%dT%H:%M:00')}</StartBoundary>
      <Enabled>true</Enabled>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <Enabled>true</Enabled>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <StartWhenAvailable>true</StartWhenAvailable>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python}</Command>
      <Arguments>{' '.join(cmd_parts[1:])}</Arguments>
      <WorkingDirectory>{PROJECT_DIR}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""
        
        with open(xml_path, 'w', encoding='utf-16') as f:
            f.write(task_xml)
        
        print(f"  📋 Windows Task Scheduler XML created:")
        print(f"     {xml_path}")
        print(f"\n  To install, run as Administrator:")
        print(f"     schtasks /create /xml \"{xml_path}\" /tn \"{task_name}\"")
        print(f"\n  To remove:")
        print(f"     schtasks /delete /tn \"{task_name}\" /f")
    
    # Linux/Mac cron
    else:
        cron_line = f"0 * * * * cd {PROJECT_DIR} && {full_cmd} >> {PROJECT_DIR}/logs/cron.log 2>&1"
        print(f"\n  📋 Add this to your crontab (crontab -e):")
        print(f"\n     {cron_line}")
    
    print(f"\n  💡 Or just run manually whenever you want to check:")
    print(f"     cd {PROJECT_DIR} && python run.py --budget-max {args.budget_max}")
    print()


def main():
    parser = argparse.ArgumentParser(
        description='Avto Flipper - Find the best car flipping deals on avto.net',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run.py                              # Quick scan with defaults
  python run.py --budget-max 3000             # Budget up to €3000
  python run.py --brand popular --year-min 2010  # Popular brands, 2010+
  python run.py --private-only                # Only private sellers
  python run.py --watch                       # Watch mode + email alerts
  python run.py --setup-cron                  # Schedule hourly checks
  python run.py --visible                     # Show browser (debug)
        """
    )
    
    # Search filters
    parser.add_argument('--budget-min', type=int, default=None, help='Min budget in EUR')
    parser.add_argument('--budget-max', '--budget', type=int, default=None, help='Max budget in EUR')
    parser.add_argument('--year-min', type=int, default=None, help='Min year')
    parser.add_argument('--year-max', type=int, default=None, help='Max year')
    parser.add_argument('--km-max', type=int, default=None, help='Max kilometers')
    parser.add_argument('--brand', '-b', default='popular', 
                        help='Brand or shortcut: popular, premium, german, french, economy, or "Audi,BMW"')
    parser.add_argument('--fuel', default='all', choices=['all', 'petrol', 'diesel', 'hybrid', 'electric'],
                        help='Fuel type')
    parser.add_argument('--seller', default='both', choices=['all', 'both', 'private', 'dealer'],
                        help='Seller type')
    parser.add_argument('--private-only', action='store_true', help='Shortcut for --seller private')
    
    # Scraper options
    parser.add_argument('--pages', type=int, default=5, help='Max pages per brand')
    parser.add_argument('--visible', action='store_true', help='Show browser window')
    parser.add_argument('--cloudflare-wait', type=int, default=18, help='Seconds to wait for Cloudflare')
    
    # Scoring
    parser.add_argument('--min-score', type=int, default=None, help='Minimum deal score (0-100)')
    parser.add_argument('--max-results', type=int, default=50, help='Max results to show')
    parser.add_argument('--show', type=int, default=20, help='Number of deals to display')
    
    # Modes
    parser.add_argument('--watch', '-w', action='store_true', help='Watch mode: scrape + email alerts')
    parser.add_argument('--setup-cron', action='store_true', help='Setup recurring cron job')
    parser.add_argument('--setup-email', action='store_true', help='Set up email configuration')
    parser.add_argument('--test-email', action='store_true', help='Send a test email')
    
    args = parser.parse_args()
    
    # Setup
    setup_logging()
    logger = logging.getLogger('avto_flipper')
    
    # Load config and apply CLI overrides
    config = load_config()
    search_cfg = config.get('search', {})
    
    if args.budget_min is None:
        args.budget_min = search_cfg.get('price_min', 500)
    if args.budget_max is None:
        args.budget_max = search_cfg.get('price_max', 5000)
    if args.year_min is None:
        args.year_min = search_cfg.get('year_min', 2005)
    if args.year_max is None:
        args.year_max = search_cfg.get('year_max', 2025)
    if args.km_max is None:
        args.km_max = search_cfg.get('km_max', 250000)
    
    if args.private_only:
        args.seller = 'private'
    
    if args.fuel == 'all':
        args.fuel = 'both'  # Fuel 0 means all
    
    # =========== MODE DISPATCH ===========
    
    # Test email
    if args.test_email:
        from email_notifier import send_test_email
        result = send_test_email(str(PROJECT_DIR / "config.json"))
        if result:
            print("✅ Test email sent! Check your inbox.")
        else:
            print("❌ Test email failed. Update config.json email settings.")
        return
    
    # Setup email via interactive
    if args.setup_email:
        setup_email_interactive(config)
        return
    
    # Setup cron
    if args.setup_cron:
        setup_cron_job(args, config)
        return
    
    # Watch mode
    if args.watch:
        result = run_watch(args, config, logger)
        
        if result['found'] > 0:
            logger.info(f"Watch complete: {result['found']} deals, {result['new']} new, email={result['sent']}")
        return
    
    # Default: interactive mode
    deals = interactive_search(args, config, logger)
    
    # Save to file
    if deals:
        output_dir = PROJECT_DIR / "data"
        output_dir.mkdir(exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = output_dir / f"deals_{timestamp}.json"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(deals, f, ensure_ascii=False, indent=2)
        
        print(f"\n💾 Saved {len(deals)} deals to {output_file}")


def setup_email_interactive(config):
    """Interactively configure email settings."""
    print("\n=== EMAIL SETUP ===")
    print("For Gmail, you need an App Password (not your regular password)")
    print("Get one at: https://myaccount.google.com/apppasswords")
    print()
    
    server = input("SMTP server [smtp.gmail.com]: ").strip() or "smtp.gmail.com"
    port = input("SMTP port [587]: ").strip() or "587"
    user = input("Email address: ").strip()
    password = input("App password: ").strip()
    
    # For SMS, they can use carrier gateways
    print("\nSend alerts to email addresses (comma separated):")
    print("  • For SMS: use your carrier's email-to-SMS gateway")
    print("    Telekom: number@telekom.si")
    print("    A1: number@a1.si")
    print("    Telemach: number@telemach.si")
    to_input = input("Recipients: ").strip()
    to_addrs = [a.strip() for a in to_input.split(',') if a.strip()]
    
    config['email'] = {
        'enabled': True,
        'smtp_server': server,
        'smtp_port': int(port),
        'smtp_user': user,
        'smtp_pass': password,
        'from_addr': user,
        'to_addrs': to_addrs,
        'subject_prefix': '[Avto Deal]',
    }
    
    save_config(config)
    print("\n✅ Email config saved! Run --test-email to verify.")


if __name__ == '__main__':
    main()
