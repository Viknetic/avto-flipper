#!/usr/bin/env python3
"""
Email Notifier - Sends deal alerts via SMTP email/SMS gateway.
"""

import json
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from datetime import datetime


class EmailNotifier:
    """Sends deal alerts via email/SMS."""

    def __init__(self, config_path=None):
        if config_path is None:
            config_path = Path(__file__).parent / "config.json"
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        email_cfg = config.get('email', {})
        self.enabled = email_cfg.get('enabled', False)
        self.smtp_server = email_cfg.get('smtp_server', 'smtp.gmail.com')
        self.smtp_port = email_cfg.get('smtp_port', 587)
        self.smtp_user = email_cfg.get('smtp_user', '')
        self.smtp_pass = email_cfg.get('smtp_pass', '')
        self.from_addr = email_cfg.get('from_addr', '')
        self.to_addrs = email_cfg.get('to_addrs', [])
        self.subject_prefix = email_cfg.get('subject_prefix', '[Avto Deal]')
        
        self.logger = logging.getLogger('email_notifier')

    def send_deal_alert(self, deals, search_summary=""):
        """Send email with top deals."""
        if not self.enabled or not self.to_addrs:
            self.logger.info("Email not configured - skipping notification")
            return False
        
        if not deals:
            self.logger.info("No deals to send")
            return True
        
        html_body = self._build_html(deals, search_summary)
        text_body = self._build_text(deals, search_summary)
        
        top_deal = deals[0]
        price = top_deal['car'].get('price', 0)
        title = top_deal['car'].get('title', 'Car')[:50]
        
        subject = f"{self.subject_prefix} {len(deals)} deals found! {title} - {price}€"
        
        return self._send_email(subject, text_body, html_body)

    def _build_text(self, deals, summary):
        """Build plain text email body."""
        lines = [
            f"🚗 AVTO DEALS FOUND! 🚗",
            f"{'=' * 50}",
            f"Search: {summary}",
            f"Time: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
            f"{'=' * 50}",
        ]
        
        for i, deal in enumerate(deals[:15]):
            car = deal['car']
            score = deal['score']
            reasons = deal.get('reasons', [])
            
            lines.append(f"\n--- DEAL #{i+1} (Score: {score:.0f}/100) ---")
            lines.append(f"  {car.get('title', 'N/A')}")
            lines.append(f"  Price: {car.get('price', 0):,} €")
            lines.append(f"  Year: {car.get('year', 'N/A')}")
            lines.append(f"  Km: {car.get('km', 0):,}")
            lines.append(f"  Fuel: {car.get('fuel', 'N/A')}")
            lines.append(f"  Trans: {car.get('transmission', 'N/A')}")
            lines.append(f"  Link: {car.get('detail_url', '')}")
            if reasons:
                lines.append(f"  Why: {', '.join(reasons[:4])}")
        
        lines.append(f"\n\n{'=' * 50}")
        lines.append(f"To change search filters, edit config.json")
        lines.append(f"Avto Flipper Bot")
        
        return '\n'.join(lines)

    def _build_html(self, deals, summary):
        """Build HTML email body."""
        rows = ''
        for i, deal in enumerate(deals[:15]):
            car = deal['car']
            score = deal['score']
            reasons = deal.get('reasons', [])
            stars = '⭐' * min(5, max(1, int(score / 20)))
            
            # Price color
            price = car.get('price', 0)
            price_color = '#22c55e' if price < 3000 else '#eab308' if price < 8000 else '#ef4444'
            
            rows += f"""
            <tr style="border-bottom: 1px solid #333; background: {'#1a1a2e' if i % 2 == 0 else '#16213e'}">
                <td style="padding: 12px; color: #fbbf24; font-weight: bold;">#{i+1}</td>
                <td style="padding: 12px;">
                    <a href="{car.get('detail_url', '#')}" style="color: #60a5fa; text-decoration: none; font-weight: bold;">
                        {car.get('title', 'N/A')}
                    </a>
                </td>
                <td style="padding: 12px; color: {price_color}; font-weight: bold; font-size: 16px;">
                    {price:,} €
                </td>
                <td style="padding: 12px; color: #ccc;">{car.get('year', 'N/A')}</td>
                <td style="padding: 12px; color: #ccc;">{car.get('km', 0):,} km</td>
                <td style="padding: 12px; color: #ccc;">{car.get('fuel', 'N/A')[:15]}</td>
                <td style="padding: 12px; color: #fbbf24;">{stars} {score:.0f}</td>
            </tr>"""
        
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: Arial, sans-serif; background: #0f172a; color: #e2e8f0; padding: 20px; margin: 0;">
    <div style="max-width: 800px; margin: 0 auto; background: #1e293b; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 6px rgba(0,0,0,0.3);">
        <div style="background: linear-gradient(135deg, #3b82f6, #8b5cf6); padding: 30px; text-align: center;">
            <h1 style="margin: 0; font-size: 28px; color: white;">🚗 Avto Deals Found!</h1>
            <p style="margin: 8px 0 0; color: rgba(255,255,255,0.9); font-size: 14px;">{summary} • {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
        </div>
        
        <div style="padding: 20px;">
            <p style="font-size: 16px; color: #94a3b8; margin-bottom: 20px;">
                Found <strong style="color: #fbbf24;">{len(deals)} potential deals</strong> worth checking out!
            </p>
            
            <table style="width: 100%; border-collapse: collapse;">
                <thead>
                    <tr style="background: #0f172a; border-bottom: 2px solid #3b82f6;">
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">#</th>
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">Car</th>
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">Price</th>
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">Year</th>
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">Km</th>
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">Fuel</th>
                        <th style="padding: 10px; text-align: left; color: #94a3b8;">Score</th>
                    </tr>
                </thead>
                <tbody>
                    {rows}
                </tbody>
            </table>
            
            <p style="margin-top: 24px; padding: 16px; background: #0f172a; border-radius: 8px; color: #94a3b8; font-size: 12px; line-height: 1.6;">
                🔗 Click car name to view listing on avto.net<br>
                ⚡ Deals found by Avto Flipper Bot • Edit config.json to change filters
            </p>
        </div>
    </div>
</body>
</html>"""

    def _send_email(self, subject, text_body, html_body=None):
        """Send email via SMTP."""
        try:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.from_addr
            msg['To'] = ', '.join(self.to_addrs)
            
            msg.attach(MIMEText(text_body, 'plain', 'utf-8'))
            if html_body:
                msg.attach(MIMEText(html_body, 'html', 'utf-8'))
            
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_pass)
                server.sendmail(self.from_addr, self.to_addrs, msg.as_string())
            
            self.logger.info(f"Email sent: {subject}")
            return True
            
        except smtplib.SMTPAuthenticationError:
            self.logger.error("SMTP auth failed - check your email credentials")
            print("\n❌ Email send FAILED: SMTP authentication error.")
            print("   For Gmail: Use an App Password (not your regular password)")
            print("   See: https://support.google.com/accounts/answer/185833")
            return False
        except Exception as e:
            self.logger.error(f"Email send failed: {e}")
            print(f"\n❌ Email send FAILED: {e}")
            return False


def send_test_email(config_path=None):
    """Send a test email to verify configuration."""
    notifier = EmailNotifier(config_path)
    
    test_deals = [{
        'score': 85.0,
        'reasons': ['Test deal', 'Good price', 'Popular brand'],
        'car': {
            'id': '12345',
            'title': 'Volkswagen Golf 1.6 TDI Test',
            'price': 4500,
            'year': 2014,
            'km': 120000,
            'fuel': 'diesel motor',
            'transmission': 'ročni menjalnik',
            'engine': '1598 ccm, 77 kW',
            'detail_url': 'https://www.avto.net/Ads/details.asp?id=12345',
            'source': 'avto.net',
            'scraped_at': datetime.now().isoformat(),
        }
    }]
    
    return notifier.send_deal_alert(test_deals, "TEST - Configuration check")


if __name__ == '__main__':
    result = send_test_email()
    if result:
        print("✅ Test email sent successfully!")
    else:
        print("❌ Test email failed. Check config.json email settings.")
