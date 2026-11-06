#!/usr/bin/env python3
"""
Job Bot - ULTIMATE EDITION (Deep-Link Extraction)
Bypasses ad-walls and blog pages to find the REAL company link.
"""

import argparse
import html
import json
import os
import re
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

BASE = Path(__file__).parent
CONFIG_FILE = BASE / "companies.json"
OUT_FILE = BASE / "jobs_output.json"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
TIMEOUT = 15
CUTOFF_DAYS = 7

# 🛑 FILTER KEYWORDS
FRESHER_KEYWORDS = [
    "fresher", "graduate", "trainee", "intern", "junior", "entry level", 
    "entry-level", "associate", "sde 1", "sde-1", "sde i", "engineer i", 
    "apprentice", "campus", "0-1", "0-2", "recent grad", "early career"
]
SENIOR_KEYWORDS = [
    "senior", "sr.", "sr ", "lead", "principal", "staff", "manager", 
    "director", "head of", "vp ", "architect", "sde 2", "sde-2", "sde 3", "sde-3"
]
INDIA_LOCATIONS = [
    "india", "bangalore", "bengaluru", "hyderabad", "pune", "chennai", 
    "mumbai", "delhi", "noida", "gurgaon", "gurugram", "kolkata", 
    "ahmedabad", "kochi", "coimbatore", "jaipur", "indore", "remote"
]
FOREIGN_LOCATIONS = [
    "united states", "usa", "u.s.", "canada", "united kingdom", "uk", 
    "london", "europe", "germany", "france", "australia", "singapore", 
    "japan", "brazil", "mexico", "dublin", "berlin", "new york", "san francisco"
]

# 🛑 DOMAINS FOR DEEP-LINK EXTRACTION
BLOG_DOMAINS = ["freshershunt", "fresheroffcampus", "freshersnow", "alljobsfresher"]
SOCIAL_DOMAINS = ["facebook", "twitter", "instagram", "whatsapp", "telegram", "t.me", "youtube", "linkedin", "google", "doubleclick"]
ATS_DOMAINS = ["workday", "myworkdayjobs", "greenhouse", "lever", "smartrecruiters", "taleo", "successfactors", "icims", "bamboohr", "zoho"]

def is_valid_job(role, location):
    role_lower = role.lower()
    loc_lower = location.lower()

    if any(k in role_lower for k in SENIOR_KEYWORDS): return False
    if not any(k in role_lower for k in FRESHER_KEYWORDS): return False

    is_foreign = any(k in loc_lower for k in FOREIGN_LOCATIONS)
    is_remote = "remote" in loc_lower or "anywhere" in loc_lower
    if is_foreign and not is_remote: return False
    if not loc_lower and "remote" in role_lower: return True

    return any(k in loc_lower for k in INDIA_LOCATIONS)

# 🛑 DEEP-LINK EXTRACTOR (Bypasses Ad-Walls)
def extract_real_apply_link(url):
    # If it's not a known ad-blog, just return it
    if not any(blog in url.lower() for blog in BLOG_DOMAINS):
        return url

    try:
        # Fetch the blog page
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        if r.status_code != 200:
            return url
        
        html_text = r.text
        
        # Find all href links in the page
        all_links = re.findall(r'href=["\'](https?://[^"\']+)["\']', html_text)
        
        # 1. Look for direct ATS links first (Workday, Greenhouse, etc.)
        for link in all_links:
            if any(ats in link.lower() for ats in ATS_DOMAINS):
                print(f"    🔗 Bypassed Ad-Wall! Found real link: {link[:50]}...")
                return link
                
        # 2. Look for links with 'apply' or 'career' in the URL
        for link in all_links:
            if any(social in link.lower() for social in SOCIAL_DOMAINS): continue
            if any(blog in link.lower() for blog in BLOG_DOMAINS): continue
            if "apply" in link.lower() or "career" in link.lower():
                print(f"    🔗 Bypassed Ad-Wall! Found apply link: {link[:50]}...")
                return link
                
        # 3. Fallback: Return the first external link that isn't social/blog
        for link in all_links:
            if any(social in link.lower() for social in SOCIAL_DOMAINS): continue
            if any(blog in link.lower() for blog in BLOG_DOMAINS): continue
            return link
                
        return url
    except Exception:
        return url

# ---------- 1. TELEGRAM SCRAPER ----------
def parse_tg_page(page_html: str, channel: str):
    posts = []
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=CUTOFF_DAYS)
    blocks = re.split(r'<div class="tgme_widget_message_wrap', page_html)[1:]
    for block in blocks:
        m = re.search(r'data-post="[^"/]+/(\d+)"', block)
        if not m: continue
        msg_id = int(m.group(1))
        d = re.search(r'<time[^>]*datetime="([^"]+)"', block)
        post_date_str = "Recent"
        if d:
            try:
                post_date = datetime.fromisoformat(d.group(1).replace("Z", "+00:00"))
                if post_date < cutoff_date: continue
                post_date_str = post_date.strftime("%Y-%m-%d")
            except: pass
        
        t = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', block, re.S)
        if not t: continue
        
        raw = t.group(1)
        text = re.sub(r"<[^>]+>", "", raw)
        
        links = [html.unescape(u) for u in re.findall(r'href="(https?://[^"]+)"', raw) if "t.me/" not in u]
        apply_link = links[0] if links else f"https://t.me/{channel}/{msg_id}"
        
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        role = lines[0][:80] if lines else "Job Opening"
        
        company = "Not specified"
        comp_match = re.search(r'(?i)(?:company|organization|hiring)\s*[:\-]\s*(.+)', text)
        if comp_match: company = comp_match.group(1).split('\n')[0][:50]
        
        location = "India" 
        loc_match = re.search(r'(?i)(?:location|city)\s*[:\-]\s*(.+)', text)
        if loc_match: location = loc_match.group(1).split('\n')[0][:50]

        if is_valid_job(role, location):
            # 🛑 EXTRACT THE REAL LINK (Bypasses the ad-wall)
            real_link = extract_real_apply_link(apply_link)
            
            posts.append({
                "source": f"telegram:{channel}",
                "id": str(msg_id),
                "posted_date": post_date_str,
                "role": role,
                "company": company,
                "location": location,
                "salary": "Not specified",
                "experience": "See post",
                "apply_link": real_link
            })
    return posts

def fetch_telegram(channel: str, pages: int):
    out, before = [], None
    for p in range(pages):
        url = f"https://t.me/s/{channel}" + (f"?before={before}" if before else "")
        try:
            r = requests.get(url, headers=UA, timeout=TIMEOUT)
            if r.status_code != 200: break
            posts = parse_tg_page(r.text, channel)
            out.extend(posts)
            if not posts: break
            before = min(int(x["id"]) for x in posts)
            time.sleep(1)
        except Exception: break
    print(f"  [Telegram] @{channel}: {len(out)} fresher jobs (Links cleaned)")
    return out

# ---------- 2. COMPANY CAREER PAGES ----------
def fetch_greenhouse(board_slug):
    try:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_slug}/jobs?content=true"
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        if r.status_code != 200: return []
        jobs = r.json().get("jobs", [])
        formatted = []
        for j in jobs:
            role = j.get("title", "Unknown Role")
            loc = (j.get("location") or {}).get("name", "Not specified")
            if is_valid_job(role, loc):
                formatted.append({
                    "source": f"ats:{board_slug}",
                    "id": str(j.get("id")),
                    "posted_date": j.get("updated_at", "")[:10],
                    "role": role,
                    "company": board_slug.capitalize(),
                    "location": loc,
                    "salary": "Not specified",
                    "experience": "See post",
                    "apply_link": j.get("absolute_url")
                })
        print(f"  [Greenhouse] {board_slug}: {len(formatted)} fresher jobs")
        return formatted
    except Exception: return []

def fetch_lever(company_slug):
    try:
        url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        if r.status_code != 200: return []
        jobs = r.json()
        formatted = []
        for j in jobs:
            role = j.get("text", "Unknown Role")
            loc = (j.get("categories") or {}).get("location", "Not specified")
            if is_valid_job(role, loc):
                formatted.append({
                    "source": f"ats:{company_slug}",
                    "id": j.get("id"),
                    "posted_date": datetime.fromtimestamp(j.get("createdAt", 0)/1000).strftime("%Y-%m-%d") if j.get("createdAt") else "Recent",
                    "role": role,
                    "company": company_slug.capitalize(),
                    "location": loc,
                    "salary": "Not specified",
                    "experience": "See post",
                    "apply_link": j.get("hostedUrl")
                })
        print(f"  [Lever] {company_slug}: {len(formatted)} fresher jobs")
        return formatted
    except Exception: return []

# ---------- MAIN ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=100)
    args = ap.parse_args()

    cfg = json.loads(CONFIG_FILE.read_text())
    all_posts = []

    print("--- STARTING ULTIMATE SCRAPE (Ad-Bypass Active) ---")

    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = []
        
        for ch in cfg.get("telegram_channels", []):
            futures.append(executor.submit(fetch_telegram, ch, 5))
        for slug in cfg.get("greenhouse", []): futures.append(executor.submit(fetch_greenhouse, slug))
        for slug in cfg.get("lever", []): futures.append(executor.submit(fetch_lever, slug))

        for future in as_completed(futures):
            all_posts.extend(future.result())

    print(f"\n✅ Scraping finished. Total valid fresher jobs found: {len(all_posts)}")

    random.shuffle(all_posts)
    results = all_posts[:args.limit]

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"📁 Saved {len(results)} filtered jobs to '{OUT_FILE.name}'")
    print("="*50)

if __name__ == "__main__":
    main()