import re
import time
import asyncio
import pandas as pd
import os
import csv
from playwright.async_api import async_playwright

# --- CONFIGURATION ---
NUM_VIDEOS_TO_SCAN = 3
HEADLESS = True
SCROLL_TIMES = 30 
CONCURRENT_TABS = 5 
MASTER_CSV_FILE = "youtube_partners_master.csv"

# Liste de mots-clés à parcourir
SEARCH_KEYWORDS = [
    # Automation & Bots
    "Crypto Trading Bot",
    "Automated Crypto Trading",
    "Best Crypto Bot 2025",
    "Grid Trading Bot",
    "Algo Trading Crypto",
    "Python Crypto Bot",
    
    # AI & Analytics
    "Crypto AI Tools",
    "AI Crypto Trading",
    "Crypto Prediction AI",
    "On-chain Analysis Tools",
    "Machine Learning Crypto",
    
    # Signals & Indicators
    "Best Crypto Indicators",
    "Buy Sell Signals Crypto",
    "TradingView Indicator Review",
    "Crypto Chart Analysis",
    "Technical Analysis Tools",
    
    # Stratégies & Tutos
    "Crypto Trading Strategy",
    "How to trade crypto",
    "Day Trading Crypto Live",
    "Scalping Crypto Strategy"
]

SPONSOR_KEYWORDS = [
    r"sponsorisé par", r"sponsored by", r"partenariat avec", 
    r"en collaboration avec", r"merci à", r"code promo", 
    r"use code", r"discount", r"offert par"
]

AFFILIATE_DOMAINS = [
    "amzn.to", "amazon.com", "bit.ly", "tinyurl.com", 
    "shopstyle", "rewardstyle", "ltk.app", "nordvpn.com", 
    "rhinoshield", "epidemicsound"
]

EMAIL_REGEX = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'

# --- GLOBAL DATABASE ---
# Dictionnaire URL -> Dict (Données de la ligne CSV)
db = {}

def load_db():
    """Charge le CSV existant en mémoire."""
    global db
    if os.path.exists(MASTER_CSV_FILE):
        try:
            # On force le type str pour éviter les problèmes de parsing
            df = pd.read_csv(MASTER_CSV_FILE, dtype=str).fillna("N/A")
            if 'Channel URL' in df.columns:
                records = df.to_dict('records')
                for row in records:
                    db[row['Channel URL']] = row
                print(f"[Info] Base de données chargée : {len(db)} chaînes.")
        except Exception as e:
            print(f"[Warning] Erreur chargement DB: {e}")

def save_db():
    """Sauvegarde la base de données complète dans le CSV."""
    global db
    if not db: return
    try:
        df = pd.DataFrame(list(db.values()))
        # On s'assure que les colonnes sont dans le bon ordre
        cols = ['Channel Name', 'Channel URL', 'Status', 'Evidence', 'Last Videos Scanned', 'Subscribers', 'Email', 'Keyword']
        # Ajout des colonnes manquantes si besoin
        for c in cols:
            if c not in df.columns: df[c] = 'N/A'
        
        df = df[cols] # Réordonner
        df.to_csv(MASTER_CSV_FILE, index=False)
        print(f"[Save] Base de données sauvegardée ({len(df)} entrées).")
    except Exception as e:
        print(f"[Error] Impossible de sauvegarder le CSV: {e}")

def update_keyword(url, new_keyword):
    """Ajoute un mot-clé à une entrée existante sans doublon."""
    if url in db:
        current_kws = db[url].get('Keyword', '')
        if current_kws == "N/A" or pd.isna(current_kws):
            db[url]['Keyword'] = new_keyword
        else:
            # On découpe, on nettoie, on ajoute si pas présent
            kws_list = [k.strip() for k in current_kws.split(',')]
            if new_keyword not in kws_list:
                kws_list.append(new_keyword)
                db[url]['Keyword'] = ", ".join(kws_list)
                print(f"    [UPDATE] {db[url]['Channel Name']} -> Ajout mot-clé: {new_keyword}")

def extract_emails(text):
    if not text: return []
    return list(set(re.findall(EMAIL_REGEX, text)))

async def block_media(route):
    if route.request.resource_type in ["image", "media", "font", "stylesheet"]:
        await route.abort()
    else:
        await route.continue_()

async def handle_consent(page):
    try:
        if "consent" in page.url or "avant d'accéder" in await page.title():
            selectors = [
                "button[aria-label='Tout accepter']",
                "button[aria-label='Accept all']",
                "form[action*='consent'] button:has-text('Tout accepter')",
                "ytd-button-renderer:has-text('Tout accepter')"
            ]
            for sel in selectors:
                if await page.locator(sel).first.is_visible():
                    await page.click(sel)
                    try: await page.wait_for_load_state("networkidle", timeout=3000)
                    except: pass
                    return True
    except: pass
    return False

async def get_subscriber_count(page):
    try:
        pattern = re.compile(r"(\d+[.,\d]*\s*[MK]?\s*(de\s+|d['’])?\s*(abonnés|subscribers|subs))", re.IGNORECASE)
        candidates = await page.locator("#channel-header, #meta, #responsive-header-wrapper").get_by_text(pattern).all()
        if not candidates: candidates = await page.get_by_text(pattern).all()

        for el in candidates:
            if await el.is_visible():
                text = (await el.inner_text()).strip()
                match = pattern.search(text)
                if match: return match.group(1)
        
        meta_lines = await page.locator("#meta-rows yt-formatted-string").all()
        for meta in meta_lines:
             text = await meta.inner_text()
             if "abonné" in text.lower() or "subscriber" in text.lower(): return text.strip()
    except: pass
    return "N/A"

async def check_video_for_sponsorship(page, video_url):
    found_emails = []
    try:
        await page.goto(video_url, wait_until="domcontentloaded")
        
        paid_promo = False
        try:
            overlay = page.locator("text='Inclut une communication commerciale'").or_(page.locator("text='Includes paid promotion'"))
            if await overlay.count() > 0 and await overlay.first.is_visible(): paid_promo = True
        except: pass

        try:
            more_btn = page.locator("#expand").first
            if await more_btn.is_visible(): await more_btn.click()
        except: pass

        desc_el = page.locator("#description-inline-expander")
        desc_text = ""
        if await desc_el.count() > 0:
            desc_text = (await desc_el.first.inner_text()).lower()
            found_emails.extend(extract_emails(await desc_el.first.inner_text()))

        result = {'is_sponsored': False, 'details': "Rien détecté", 'type': 'NONE', 'emails': found_emails}

        if paid_promo:
            result.update({'is_sponsored': True, 'details': "Label officiel", 'type': 'CONFIRMED'})
            return result

        found_links = [d for d in AFFILIATE_DOMAINS if d in desc_text]
        if found_links:
            result.update({'is_sponsored': True, 'details': f"Affiliation: {', '.join(found_links)}", 'type': 'CONFIRMED'})
            return result
        
        found_kws = [k for k in SPONSOR_KEYWORDS if re.search(k, desc_text)]
        if found_kws:
            result.update({'is_sponsored': False, 'details': f"Suspect: {', '.join(found_kws)}", 'type': 'TO_CHECK'})
            return result

        return result
    except: return {'is_sponsored': False, 'details': "Error", 'type': 'ERROR', 'emails': []}

async def process_channel(context, channel_url, channel_name, keyword, semaphore):
    async with semaphore: 
        page = await context.new_page()
        await page.route("**/*", block_media)
        
        print(f"[*] Traitement: {channel_name}")
        collected_emails = set()
        subscribers = "N/A"

        try:
            await page.goto(f"{channel_url}/videos", wait_until="domcontentloaded")
            await handle_consent(page)
            
            try: await page.wait_for_selector("ytd-rich-grid-renderer, ytd-grid-video-renderer, #contents", timeout=4000)
            except:
                if await handle_consent(page):
                     try: await page.wait_for_selector("ytd-rich-grid-renderer, #contents", timeout=4000)
                     except: pass
            
            subscribers = await get_subscriber_count(page)

            try:
                header_desc = page.locator("#channel-header .yt-description-preview, #description-container, #meta-more-icon").first
                if await header_desc.is_visible():
                    await header_desc.click()
                    await page.wait_for_timeout(500)
                    modal_text = await page.locator("#description-container, ytd-channel-about-metadata-renderer").first.inner_text()
                    collected_emails.update(extract_emails(modal_text))
            except: pass

            video_links = await page.locator("a#video-title, a#video-title-link").all()
            urls_to_scan = []
            for link in video_links:
                href = await link.get_attribute("href")
                if href and "/watch" in href:
                    full_url = f"https://www.youtube.com{href}"
                    if full_url not in urls_to_scan: urls_to_scan.append(full_url)
                if len(urls_to_scan) >= NUM_VIDEOS_TO_SCAN: break

            if not urls_to_scan:
                await page.close()
                return None

            channel_status = "NONE"
            evidence = []

            for v_url in urls_to_scan:
                result = await check_video_for_sponsorship(page, v_url)
                if result.get('emails'): collected_emails.update(result['emails'])
                
                if result['type'] == 'CONFIRMED':
                    channel_status = "CONFIRMED_PARTNER"
                    evidence.append(result['details'])
                elif result['type'] == 'TO_CHECK' and channel_status != "CONFIRMED_PARTNER":
                    channel_status = "MANUAL_CHECK"
                    evidence.append(result['details'])

            await page.close()
            
            return {
                'Channel Name': channel_name,
                'Channel URL': channel_url,
                'Status': channel_status,
                'Evidence': " | ".join(evidence) if evidence else "Clean",
                'Last Videos Scanned': len(urls_to_scan),
                'Subscribers': subscribers,
                'Email': ", ".join(collected_emails) if collected_emails else "N/A",
                'Keyword': keyword
            }

        except Exception as e:
            print(f"    [!] Fail {channel_name}: {e}")
            await page.close()
            return None

async def run():
    print(f"[INIT] Démarrage du scraper ASYNC (Threads: {CONCURRENT_TABS})")
    load_db() # Charge les données existantes

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=HEADLESS)
        context = await browser.new_context(locale="fr-FR", user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        sem = asyncio.Semaphore(CONCURRENT_TABS)

        for keyword in SEARCH_KEYWORDS:
            print(f"\n=== Recherche : {keyword} ===")
            page = await context.new_page()
            # On NE bloque PAS les ressources sur la page de recherche pour assurer le chargement du layout/scroll
            # await page.route("**/*", block_media) 
            
            try:
                await page.goto(f"https://www.youtube.com/results?search_query={keyword.replace(' ', '+')}&sp=EgIQAg%253D%253D")
                await handle_consent(page)
                
                print(f"[Info] Scrolling...")
                last_count = 0
                for i in range(SCROLL_TIMES):
                    await page.mouse.wheel(0, 15000)
                    await page.wait_for_timeout(750) # Temps un peu plus long pour le chargement
                    
                    # Petit log pour voir si ça avance
                    if i % 5 == 0:
                        count = await page.locator("ytd-channel-renderer").count()
                        print(f"    Scroll {i}/{SCROLL_TIMES} - Chaînes visibles: {count}")
                
                channel_elements = await page.locator("ytd-channel-renderer").all()
                print(f"--> {len(channel_elements)} chaînes trouvées.")

                channels_to_process = []
                for el in channel_elements:
                    try:
                        name = await el.locator("#text").first.inner_text()
                        url_rel = await el.locator("#main-link").first.get_attribute("href")
                        full_url = f"https://www.youtube.com{url_rel}"
                        
                        # LOGIQUE DE DÉDOUBLONNAGE INTELLIGENTE
                        if full_url in db:
                            # Déjà connu : on met à jour le Keyword et on passe
                            update_keyword(full_url, keyword)
                        else:
                            # Inconnu : on ajoute à la liste à scraper
                            channels_to_process.append((name, full_url))
                    except: pass
                
                await page.close()
                
                if channels_to_process:
                    print(f"    -> {len(channels_to_process)} nouvelles chaînes à analyser...")
                    tasks = []
                    for name, url in channels_to_process:
                        task = asyncio.create_task(process_channel(context, url, name, keyword, sem))
                        tasks.append(task)
                    
                    for completed_task in asyncio.as_completed(tasks):
                        result = await completed_task
                        if result:
                            print(f"    [DONE] {result['Channel Name']} -> {result['Subscribers']} subs")
                            # Ajout à la DB en mémoire
                            db[result['Channel URL']] = result
                
                # Sauvegarde après chaque mot-clé
                save_db()

            except Exception as e:
                print(f"[ERROR] Keyword '{keyword}': {e}")
                try: await page.close()
                except: pass

        await browser.close()

if __name__ == "__main__":
    asyncio.run(run())
