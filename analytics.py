from collections import Counter, defaultdict
from urllib.parse import urldefrag, urlparse
import re
import threading

_WORD_RE = re.compile(r"[a-z0-9']+")


class Analytics:
    def __init__(self, stopwords=None):
        self.lock = threading.Lock()

        self.unique_urls = set()  # all unique URLs (defragmented)
        self.word_freq = Counter()  # global word frequencies
        self.longest_url = None
        self.longest_count = 0

        # subdomain -> set of unique URLs in that subdomain (for any *.uci.edu)
        self.subdomain_to_urls = defaultdict(set)

        self.stopwords = set(stopwords or [])

    def _tokenize(self, text: str):
        for m in _WORD_RE.finditer(text.lower()):
            w = m.group(0)
            if w in self.stopwords:
                continue
            # Optional: ignore 1-char tokens (often noise)
            if len(w) <= 1:
                continue
            yield w

    def note_page(self, url: str, text: str):
        """Call once per successfully-processed HTML page."""
        url = urldefrag(url)[0]
        parsed = urlparse(url)
        host = parsed.netloc.lower().split(":")[0]

        words = list(self._tokenize(text))
        wc = len(words)

        with self.lock:
            # unique pages (per assignment definition)
            self.unique_urls.add(url)

            # update longest page
            if wc > self.longest_count:
                self.longest_count = wc
                self.longest_url = url

            # update global word freq
            self.word_freq.update(words)

            # subdomain counts for *.uci.edu
            if host.endswith(".uci.edu"):
                self.subdomain_to_urls[host].add(url)

    def write_report(self, filepath="report.txt"):
        with self.lock:
            unique_count = len(self.unique_urls)
            longest_url = self.longest_url
            longest_wc = self.longest_count

            top50 = self.word_freq.most_common(50)

            # subdomains: alphabetical by host
            subdomain_lines = []
            for sub in sorted(self.subdomain_to_urls.keys()):
                subdomain_lines.append(f"{sub}, {len(self.subdomain_to_urls[sub])}")

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"1) Unique pages found: {unique_count}\n\n")
            f.write("2) Longest page (by word count):\n")
            f.write(f"   {longest_url}\n")
            f.write(f"   {longest_wc} words\n\n")

            f.write("3) Top 50 most common words (stopwords removed):\n")
            for w, c in top50:
                f.write(f"   {w}: {c}\n")
            f.write("\n")

            f.write("4) Subdomains in uci.edu and unique page counts:\n")
            for line in subdomain_lines:
                f.write(f"   {line}\n")
