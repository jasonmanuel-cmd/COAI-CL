import csv
import logging
import os
import queue
import random
import re
import threading
import time
from collections import deque
from datetime import datetime
from urllib.parse import quote_plus

import requests
import schedule
from bs4 import BeautifulSoup
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE_DIR, "coai_leads.csv")
LOG_PATH = os.path.join(BASE_DIR, "coai_scraper.log")
DASHBOARD_PATH = os.path.join(BASE_DIR, "coai_dashboard.html")

SCRAPER_API_URL = "https://api.scraperapi.com"
REQUEST_TIMEOUT = int(os.getenv("SCRAPER_REQUEST_TIMEOUT", "45"))
MAX_LOG_LINES = 1200
MAX_RECENT_LEADS = 1200
DEFAULT_MAX_WORKERS = int(os.getenv("SCRAPER_MAX_WORKERS", "8"))
DEFAULT_MAX_PAGES_PER_QUERY = int(os.getenv("SCRAPER_MAX_PAGES_PER_QUERY", "2"))
DEFAULT_MAX_CITIES = int(os.getenv("SCRAPER_MAX_CITIES", "0"))  # 0 = all
MAX_RETRIES = int(os.getenv("SCRAPER_MAX_RETRIES", "3"))
BASE_COOLDOWN_SECONDS = int(os.getenv("SCRAPER_CITY_COOLDOWN", "120"))

KEYWORDS = [
    "website repair",
    "website fix",
    "website broken",
    "website not working",
    "need website help",
    "need website repairs",
    "website update needed",
    "website redesign help",
    "need web developer",
    "looking for web developer",
    "website maintenance",
    "fix my website",
    "need SEO help",
    "SEO services",
    "local SEO help",
    "google ranking help",
    "google business profile help",
    "website speed fix",
    "wordpress fix",
    "website troubleshooting",
]

SEARCH_PATHS = ["/search/ggg", "/search/cps", "/search/biz"]
CSV_HEADERS = [
    "Date Scraped",
    "Platform",
    "Title",
    "URL",
    "Snippet",
    "Keyword Hit",
    "City",
    "State",
    "Region",
    "Posted Date",
    "Priority",
    "Score",
    "Scam Flag",
    "Scam Reason",
    "Status",
    "Notes",
]

REGION_BY_STATE = {
    "ME": "Eastern", "NH": "Eastern", "VT": "Eastern", "MA": "Eastern", "RI": "Eastern", "CT": "Eastern",
    "NY": "Eastern", "NJ": "Eastern", "PA": "Eastern", "DE": "Eastern", "MD": "Eastern", "DC": "Eastern",
    "VA": "Eastern", "WV": "Eastern", "NC": "Eastern", "SC": "Eastern", "GA": "Eastern", "FL": "Eastern",
    "KY": "Eastern", "TN": "Central", "AL": "Central", "MS": "Central", "LA": "Central", "AR": "Central",
    "MO": "Central", "IA": "Central", "MN": "Central", "WI": "Central", "IL": "Central", "MI": "Eastern",
    "IN": "Eastern", "OH": "Eastern", "ND": "Central", "SD": "Central", "NE": "Central", "KS": "Central",
    "OK": "Central", "TX": "Central", "MT": "Mountain", "WY": "Mountain", "CO": "Mountain", "NM": "Mountain",
    "ID": "Mountain", "UT": "Mountain", "AZ": "Mountain", "NV": "Pacific", "CA": "Pacific", "OR": "Pacific",
    "WA": "Pacific", "AK": "Pacific", "HI": "Pacific",
}

app = Flask(__name__)
CORS(app)

log_lines = deque(maxlen=MAX_LOG_LINES)
recent_leads = deque(maxlen=MAX_RECENT_LEADS)
seen_urls = set()
state_counts = {}
city_failures = {}
city_cooldown_until = {}

state = {
    "running": False,
    "status": "Idle",
    "tasks_done": 0,
    "tasks_total": 0,
    "total_leads": 0,
    "hot_count": 0,
    "warm_count": 0,
    "cold_count": 0,
    "scams_filtered": 0,
    "blocked_cities": 0,
    "proxies_active": 1,
    "region": "",
    "start_time": "",
}
engine_config = {
    "workers": DEFAULT_MAX_WORKERS,
    "pages_per_query": DEFAULT_MAX_PAGES_PER_QUERY,
    "max_cities": DEFAULT_MAX_CITIES,
    "max_retries": MAX_RETRIES,
}

state_lock = threading.Lock()
io_lock = threading.Lock()
seen_lock = threading.Lock()
stop_event = threading.Event()
runner_thread = None
http = requests.Session()


def load_scraperapi_key() -> str:
    env_key = os.environ.get("SCRAPER_API_KEY", "").strip()
    if env_key:
        return env_key

    fix_path = os.path.join(BASE_DIR, "fix.py")
    if os.path.exists(fix_path):
        try:
            with open(fix_path, "r", encoding="utf-8") as f:
                text = f.read()
            m = re.search(r"SCRAPER_API_KEY\s*=\s*['\"]([^'\"]+)['\"]", text)
            if m:
                candidate = m.group(1).strip()
                if candidate and "YOUR_" not in candidate:
                    return candidate
        except Exception:
            return ""
    return ""


SCRAPER_API_KEY = load_scraperapi_key()


def ensure_csv() -> None:
    if os.path.exists(CSV_PATH):
        return
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADERS)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str, level: str = "INFO") -> None:
    line = f"{now_str()} [{level}] {msg}"
    with io_lock:
        log_lines.append(line)
    if level == "ERROR":
        logging.error(msg)
    elif level == "WARNING":
        logging.warning(msg)
    else:
        logging.info(msg)


def score_lead(title: str, snippet: str, keyword: str) -> tuple[str, int]:
    text = f"{title} {snippet} {keyword}".lower()
    bad_tokens = ["crypto", "casino", "adult", "loan", "betting", "gambling", "forex"]
    if any(t in text for t in bad_tokens):
        return "Scam", 0

    score = 20
    if any(t in text for t in ["urgent", "asap", "today", "immediately"]):
        score += 25
    if any(t in text for t in ["need", "help", "looking for", "hire"]):
        score += 20
    if any(t in text for t in ["fix", "repair", "broken", "issue", "error"]):
        score += 20
    if any(t in text for t in ["wordpress", "shopify", "seo", "google", "website"]):
        score += 10
    if len(snippet) > 120:
        score += 8
    score = min(score, 100)

    if score >= 70:
        return "Hot", score
    if score >= 40:
        return "Warm", score
    return "Cold", score


def parse_city_and_state(url: str) -> tuple[str, str]:
    host = url.split("//", 1)[-1].split("/", 1)[0]
    city = host.split(".")[0]
    state_code = ""
    if "/" in url:
        chunks = url.split("/")
        if len(chunks) > 3 and len(chunks[3]) == 2:
            state_code = chunks[3].upper()
    return city, state_code


def is_blocked_html(html: str) -> bool:
    h = html.lower()
    return "captcha" in h or "blocked" in h or "access denied" in h


def fetch_scraperapi(target_url: str, city_key: str) -> str:
    if not SCRAPER_API_KEY:
        raise RuntimeError("Missing SCRAPER_API_KEY environment variable")

    retries = max(1, int(engine_config.get("max_retries", MAX_RETRIES)))
    for attempt in range(1, retries + 1):
        params = {
            "api_key": SCRAPER_API_KEY,
            "url": target_url,
            "country_code": "us",
            "keep_headers": "true",
            "premium": "false",
            "session_number": str(abs(hash(city_key)) % 100000),
        }
        try:
            r = http.get(SCRAPER_API_URL, params=params, timeout=REQUEST_TIMEOUT)
            r.raise_for_status()
            return r.text
        except Exception as e:
            if attempt >= retries:
                raise e
            backoff = (2 ** (attempt - 1)) + random.uniform(0.2, 1.2)
            time.sleep(backoff)
    raise RuntimeError("Unexpected retry loop exit")


def get_city_urls(max_cities: int) -> list[str]:
    try:
        html = fetch_scraperapi("https://www.craigslist.org/about/sites", "sites-index")
    except Exception as e:
        log(f"[WARN] ScraperAPI city index failed, using direct fallback: {e}", "WARNING")
        r = http.get(
            "https://www.craigslist.org/about/sites",
            timeout=REQUEST_TIMEOUT,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                )
            },
        )
        r.raise_for_status()
        html = r.text
    soup = BeautifulSoup(html, "html.parser")
    urls = []
    for a in soup.select("a[href*='.craigslist.org']"):
        href = (a.get("href") or "").strip()
        if not href:
            continue
        if href.startswith("//"):
            href = f"https:{href}"
        if href.startswith("http://"):
            href = "https://" + href[len("http://"):]
        if href.startswith("https://") and ".craigslist.org" in href:
            urls.append(href.rstrip("/"))

    deduped = []
    seen_hosts = set()
    for u in urls:
        host = u.split("//", 1)[-1].split("/", 1)[0]
        if host in seen_hosts:
            continue
        seen_hosts.add(host)
        deduped.append(u)

    random.shuffle(deduped)
    if max_cities > 0:
        deduped = deduped[:max_cities]
    return deduped


def parse_results(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("li.cl-search-result")
    if not cards:
        cards = soup.select("li.result-row")
    rows = []
    for card in cards:
        title_el = card.select_one("a.cl-app-anchor") or card.select_one("a.result-title")
        if not title_el:
            continue
        title = title_el.get_text(" ", strip=True)
        url = (title_el.get("href") or "").strip()
        if not title or not url:
            continue
        date_el = card.select_one("time")
        posted = (date_el.get("datetime") or date_el.get_text(" ", strip=True)) if date_el else ""
        snippet_el = card.select_one(".meta") or card.select_one(".result-meta")
        snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        rows.append(
            {
                "title": title,
                "url": url,
                "posted": posted,
                "snippet": snippet[:260],
            }
        )
    return rows


def save_lead(row: dict) -> None:
    with io_lock:
        with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([row.get(h, "") for h in CSV_HEADERS])


def mark_city_failure(city_name: str) -> None:
    now = time.time()
    fails = city_failures.get(city_name, 0) + 1
    city_failures[city_name] = fails
    cooldown = BASE_COOLDOWN_SECONDS * min(fails, 5)
    city_cooldown_until[city_name] = now + cooldown
    with state_lock:
        state["blocked_cities"] += 1


def city_available(city_name: str) -> bool:
    until = city_cooldown_until.get(city_name, 0)
    return time.time() >= until


def reset_run_counters() -> None:
    with state_lock:
        state["tasks_done"] = 0
        state["tasks_total"] = 0
        state["total_leads"] = 0
        state["hot_count"] = 0
        state["warm_count"] = 0
        state["cold_count"] = 0
        state["scams_filtered"] = 0
        state["blocked_cities"] = 0
        state["region"] = ""
    with io_lock:
        state_counts.clear()
        recent_leads.clear()
    with seen_lock:
        seen_urls.clear()
    city_failures.clear()
    city_cooldown_until.clear()


def build_task_queue(city_urls: list[str], pages_per_query: int) -> queue.Queue:
    q = queue.Queue()
    for city in city_urls:
        for path in SEARCH_PATHS:
            for keyword in KEYWORDS:
                for page in range(pages_per_query):
                    q.put((city, path, keyword, page))
    with state_lock:
        state["tasks_total"] = q.qsize()
    return q


def handle_task(city_url: str, path: str, keyword: str, page: int) -> None:
    city_name, state_abbr = parse_city_and_state(city_url)
    if not city_available(city_name):
        with state_lock:
            state["tasks_done"] += 1
        return

    offset = page * 120
    query = quote_plus(keyword)
    target = f"{city_url}{path}?query={query}&sort=date&s={offset}"

    with state_lock:
        state["region"] = REGION_BY_STATE.get(state_abbr, "Unknown")

    try:
        html = fetch_scraperapi(target, city_name)
        if is_blocked_html(html):
            mark_city_failure(city_name)
            log(f"CAPTCHA/BLOCK detected: {city_name}", "WARNING")
            with state_lock:
                state["tasks_done"] += 1
            return

        parsed = parse_results(html)
        hits = 0
        for item in parsed:
            with seen_lock:
                if item["url"] in seen_urls:
                    continue
                seen_urls.add(item["url"])

            priority, score = score_lead(item["title"], item["snippet"], keyword)
            if priority == "Scam":
                with state_lock:
                    state["scams_filtered"] += 1
                continue

            lead = {
                "Date Scraped": now_str(),
                "Platform": f"Craigslist-{city_name}",
                "Title": item["title"],
                "URL": item["url"],
                "Snippet": item["snippet"],
                "Keyword Hit": keyword,
                "City": city_name,
                "State": state_abbr or "Online",
                "Region": REGION_BY_STATE.get(state_abbr, "Unknown"),
                "Posted Date": item["posted"],
                "Priority": priority,
                "Score": score,
                "Scam Flag": "No",
                "Scam Reason": "",
                "Status": "New",
                "Notes": "",
            }
            save_lead(lead)
            with io_lock:
                recent_leads.appendleft(lead)
            with state_lock:
                state["total_leads"] += 1
                if priority == "Hot":
                    state["hot_count"] += 1
                elif priority == "Warm":
                    state["warm_count"] += 1
                else:
                    state["cold_count"] += 1
            if state_abbr:
                with io_lock:
                    state_counts[state_abbr] = state_counts.get(state_abbr, 0) + 1
            hits += 1

        if hits > 0:
            log(f"[CL] {city_name} '{keyword}' p{page + 1} -> {hits} hits")

    except Exception as e:
        mark_city_failure(city_name)
        log(f"Fetch/parser error {city_name}: {e}", "WARNING")
    finally:
        with state_lock:
            state["tasks_done"] += 1
            done = state["tasks_done"]
            total = state["tasks_total"]
            if done % 100 == 0 and total > 0:
                state["status"] = f"Running ({done}/{total})"


def worker_loop(task_queue: queue.Queue) -> None:
    while not stop_event.is_set():
        try:
            city_url, path, keyword, page = task_queue.get(timeout=0.8)
        except queue.Empty:
            return
        try:
            handle_task(city_url, path, keyword, page)
        finally:
            task_queue.task_done()


def scrape_once(run_config: dict | None = None) -> None:
    reset_run_counters()
    stop_event.clear()
    with state_lock:
        state["running"] = True
        state["status"] = "Fetching Craigslist cities..."
        state["start_time"] = datetime.now().strftime("%H:%M:%S")

    try:
        cfg = dict(engine_config)
        if run_config:
            cfg.update(run_config)
        worker_count = max(1, int(cfg.get("workers", DEFAULT_MAX_WORKERS)))
        pages_per_query = max(1, int(cfg.get("pages_per_query", DEFAULT_MAX_PAGES_PER_QUERY)))
        max_cities = max(0, int(cfg.get("max_cities", DEFAULT_MAX_CITIES)))

        city_urls = get_city_urls(max_cities=max_cities)
        task_queue = build_task_queue(city_urls, pages_per_query=pages_per_query)
        log(f"Loaded {len(city_urls)} Craigslist city domains")
        log(
            f"{task_queue.qsize()} tasks queued "
            f"({len(KEYWORDS)} keywords x {len(SEARCH_PATHS)} sections x {pages_per_query} pages)"
        )
        with state_lock:
            state["status"] = f"Running {task_queue.qsize()} tasks with {worker_count} workers"

        worker_threads = []
        for _ in range(worker_count):
            t = threading.Thread(target=worker_loop, args=(task_queue,), daemon=True)
            worker_threads.append(t)
            t.start()

        while any(t.is_alive() for t in worker_threads):
            if stop_event.is_set():
                with state_lock:
                    state["status"] = "Stopping..."
                break
            time.sleep(0.6)

        stop_event.set()
        for t in worker_threads:
            t.join(timeout=2.0)

        with state_lock:
            state["running"] = False
            if state["status"] not in {"Stopped by user", "Stopping..."}:
                state["status"] = "Run complete"
            if state["status"] == "Stopping...":
                state["status"] = "Stopped by user"
            total = state["total_leads"]
            hot = state["hot_count"]
            warm = state["warm_count"]
            cold = state["cold_count"]
            scams = state["scams_filtered"]

        log(f"DONE leads={total} hot={hot} warm={warm} cold={cold} scams={scams}")
    except Exception as e:
        with state_lock:
            state["running"] = False
            state["status"] = "Run crashed"
        log(f"Fatal run error: {e}", "ERROR")


def start_run_in_background() -> tuple[bool, str]:
    global runner_thread
    if not SCRAPER_API_KEY:
        return False, "Missing SCRAPER_API_KEY (set env var or update fix.py)."
    with state_lock:
        if state["running"]:
            return False, "Scraper already running."
    runner_thread = threading.Thread(target=scrape_once, daemon=True)
    runner_thread.start()
    return True, "Scraper run started."


def scheduler_loop() -> None:
    schedule.every().day.at("07:00").do(lambda: start_run_in_background())
    while True:
        schedule.run_pending()
        time.sleep(1.0)


@app.route("/")
def root():
    if os.path.exists(DASHBOARD_PATH):
        return send_file(DASHBOARD_PATH)
    return "COAI scraper API online", 200


@app.route("/api/status")
def api_status():
    with state_lock:
        payload = dict(state)
    with io_lock:
        payload["state_counts"] = dict(state_counts)
    payload["engine"] = {
        "workers": int(engine_config.get("workers", DEFAULT_MAX_WORKERS)),
        "pages_per_query": int(engine_config.get("pages_per_query", DEFAULT_MAX_PAGES_PER_QUERY)),
        "max_retries": int(engine_config.get("max_retries", MAX_RETRIES)),
        "max_cities": int(engine_config.get("max_cities", DEFAULT_MAX_CITIES)),
    }
    return jsonify(payload)


@app.route("/api/logs")
def api_logs():
    limit = int(request.args.get("limit", 80))
    limit = max(1, min(limit, MAX_LOG_LINES))
    with io_lock:
        logs = list(log_lines)[-limit:]
    return jsonify({"logs": logs})


@app.route("/api/leads")
def api_leads():
    limit = int(request.args.get("limit", 20))
    limit = max(1, min(limit, MAX_RECENT_LEADS))
    with io_lock:
        leads = list(recent_leads)[:limit]
    return jsonify({"leads": leads})


@app.route("/api/start", methods=["POST"])
def api_start():
    ok, msg = start_run_in_background()
    code = 200 if ok else (400 if "Missing SCRAPER_API_KEY" in msg else 409)
    return jsonify({"ok": ok, "msg": msg}), code


@app.route("/api/start-test", methods=["POST"])
def api_start_test():
    global runner_thread
    if not SCRAPER_API_KEY:
        return jsonify({"ok": False, "msg": "Missing SCRAPER_API_KEY (set env var or update fix.py)."}), 400
    with state_lock:
        if state["running"]:
            return jsonify({"ok": False, "msg": "Scraper already running."}), 409
    test_cfg = {
        "workers": 3,
        "pages_per_query": 1,
        "max_cities": 15,
        "max_retries": 2,
    }
    runner_thread = threading.Thread(target=scrape_once, kwargs={"run_config": test_cfg}, daemon=True)
    runner_thread.start()
    log("TEST RUN launched: workers=3 pages=1 max_cities=15 retries=2")
    return jsonify({"ok": True, "msg": "Test run started (15 cities)."})


@app.route("/api/stop", methods=["POST"])
def api_stop():
    with state_lock:
        running = state["running"]
    if not running:
        return jsonify({"ok": False, "msg": "Scraper is not running."}), 409
    stop_event.set()
    with state_lock:
        state["status"] = "Stopping..."
    return jsonify({"ok": True, "msg": "Stop signal sent."})


@app.route("/api/proxies/refresh", methods=["POST"])
def api_proxy_refresh():
    log("[PROXY] ScraperAPI mode active -- no local proxy pool to refresh.")
    with state_lock:
        state["proxies_active"] = 1
    return jsonify({"ok": True, "msg": "ScraperAPI mode active."})


@app.route("/api/config", methods=["POST"])
def api_config():
    body = request.get_json(silent=True) or {}
    with state_lock:
        if state["running"]:
            return jsonify({"ok": False, "msg": "Cannot change config while running."}), 409
        try:
            workers = max(1, min(20, int(body.get("workers", engine_config["workers"]))))
            pages = max(1, min(5, int(body.get("pages_per_query", engine_config["pages_per_query"]))))
            cities = max(0, min(500, int(body.get("max_cities", engine_config["max_cities"]))))
            retries = max(1, min(6, int(body.get("max_retries", engine_config["max_retries"]))))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "msg": "Invalid config values."}), 400
        engine_config["workers"] = workers
        engine_config["pages_per_query"] = pages
        engine_config["max_cities"] = cities
        engine_config["max_retries"] = retries
    log(f"Engine config updated: workers={workers} pages={pages} cities={cities} retries={retries}")
    return jsonify({"ok": True, "msg": "Engine config updated.", "engine": dict(engine_config)})


def bootstrap_logger() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def main() -> None:
    ensure_csv()
    bootstrap_logger()
    log("COAI Lead Scraper GOD MODE (ScraperAPI) booting")
    if not SCRAPER_API_KEY:
        log("SCRAPER_API_KEY missing. Set env var before starting runs.", "WARNING")
        with state_lock:
            state["status"] = "Missing SCRAPER_API_KEY"
    else:
        with state_lock:
            state["status"] = "Idle"

    threading.Thread(target=scheduler_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=5000, debug=False)


if __name__ == "__main__":
    main()