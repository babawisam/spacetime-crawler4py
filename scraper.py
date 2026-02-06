import re
from urllib.parse import urlparse, urljoin, urldefrag
from bs4 import BeautifulSoup
from analytics import Analytics
import atexit

ALLOWED_BASE_DOMAINS = {
    "ics.uci.edu",
    "cs.uci.edu",
    "informatics.uci.edu",
    "stat.uci.edu",
}


def load_stopwords(path="stopwords.txt"):
    s = set()
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            w = line.strip().lower()
            if w:
                s.add(w)
    return s


STOPWORDS = load_stopwords("stopwords.txt")
ANALYTICS = Analytics(stopwords=STOPWORDS)
atexit.register(lambda: ANALYTICS.write_report("report.txt"))


def visible_text_from_html(content: bytes) -> str:
    soup = BeautifulSoup(content, "html.parser")

    # remove junk
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    return soup.get_text(" ", strip=True)


def scraper(url, resp):
    if resp is None:
        return []

    if resp.status != 200:
        print(f"[{resp.status}] {url}")
        return []

    # ---- analytics hook ----
    try:
        rr = resp.raw_response
        if rr and rr.content:
            # Check content type if available
            ctype = ""
            if hasattr(rr, "headers") and rr.headers:
                ctype = rr.headers.get("Content-Type", "").lower()

            # Only analyze HTML pages
            if "text/html" in ctype or not ctype:
                final_url = rr.url if getattr(rr, "url", None) else resp.url
                text = visible_text_from_html(rr.content)
                if text:
                    ANALYTICS.note_page(final_url, text)
    except Exception as e:
        print(f"[analytics error] {url} -> {e}")

    links = extract_next_links(url, resp)
    return [link for link in links if is_valid(link)]


def extract_next_links(url, resp):
    # Implementation required.
    # url: the URL that was used to get the page
    # resp.url: the actual url of the page
    # resp.status: the status code returned by the server. 200 is OK, you got the page. Other numbers mean that there was some kind of problem.
    # resp.error: when status is not 200, you can check the error here, if needed.
    # resp.raw_response: this is where the page actually is. More specifically, the raw_response has two parts:
    #         resp.raw_response.url: the url, again
    #         resp.raw_response.content: the content of the page!
    # Return a list with the hyperlinks (as strings) scrapped from resp.raw_response.content
    if resp is None or resp.status != 200:
        return []

    if resp.raw_response is None or resp.raw_response.content is None:
        return []

    content = resp.raw_response.content
    if not content:
        return []

    base_url = resp.raw_response.url if getattr(resp.raw_response, "url", None) else resp.url

    soup = BeautifulSoup(content, "html.parser")

    links = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a.get("href")
        if not href:
            continue
        href = href.strip()
        if href.startswith("#"):
            continue
        if href.startswith("mailto:") or href.startswith("javascript:") or href.startswith("tel:"):
            continue

        abs_url = urljoin(base_url, href)
        abs_url, _ = urldefrag(abs_url)
        if abs_url not in seen:
            seen.add(abs_url)
            links.append(abs_url)

    return links


def allowed_host(host: str) -> bool:
    host = host.lower()
    for base in ALLOWED_BASE_DOMAINS:
        if host == base or host.endswith("." + base):
            return True
    return False


def is_valid(url):
    # Decide whether to crawl this url or not. 
    # If you decide to crawl it, return True; otherwise return False.
    # There are already some conditions that return False.
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False

        host = parsed.netloc.lower().split(":")[0]
        if not host or not allowed_host(host):
            return False

        path = parsed.path.lower()

        # --- Event/calendar traps on ics.uci.edu ---
        if host == "ics.uci.edu" or host.endswith(".ics.uci.edu"):
            # Big event listing families
            if path.startswith("/events/") and any(k in path for k in ["/list", "/week", "/month", "/today"]):
                return False
            # Date endpoints that explode (e.g. /events/2025-10-15)
            if re.match(r"^/events/\d{4}-\d{2}-\d{2}/?$", path):
                return False

        q = parsed.query.lower()
        if "ical=1" in q or "eventdisplay=past" in q or "tribe__" in q:
            return False

        # Known dead/low-value archive families on stat.uci.edu (from your logs)
        if path.startswith("/seminar-series/seminar-series-archive/"):
            return False
        if path.startswith("/ics/statistics/research/seminarseries/"):
            return False
        if path.startswith("/wp-content/uploads/"):
            return False
        if (host == "flamingo.ics.uci.edu") and path.startswith("/releases/"):
            return False

        if len(url) > 300:
            return False
        if parsed.query.count("&") > 10:
            return False


        return not re.match(
            r".*\.(css|js|bmp|gif|jpe?g|ico"
            + r"|png|tiff?|mid|mp2|mp3|mp4"
            + r"|wav|avi|mov|mpeg|ram|m4v|mkv|ogg|ogv|pdf"
            + r"|ps|eps|tex|ppt|pptx|doc|docx|xls|xlsx|names"
            + r"|data|dat|exe|bz2|tar|msi|bin|7z|psd|dmg|iso"
            + r"|epub|dll|cnf|tgz|sha1"
            + r"|thmx|mso|arff|rtf|jar|csv"
            + r"|rm|smil|wmv|swf|wma|zip|rar|gz|txt)$", parsed.path.lower())

    except TypeError:
        return False
