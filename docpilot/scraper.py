"""Talk to the Anakin scraper and discover the pages that make up a docs site.

Scraping contract (self-hosted OSS, port 8080 — verified against the public repo):
    POST /v1/scrape  { "url": "...", "useBrowser": true|false }
    -> { "markdown": "...", "html": "...", "url": "...", "status": "completed", ... }

The hosted anakin.io API uses the same shape; set ANAKIN_API_KEY to route through it.
"""
from __future__ import annotations

import urllib.parse as up
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

from .config import Config


@dataclass
class Page:
    url: str
    markdown: str
    html: str = ""


class ScrapeError(RuntimeError):
    pass


class AnakinScraper:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.base = cfg.anakin_api_url.rstrip("/")
        self.session = requests.Session()
        if cfg.anakin_api_key:
            # Hosted API: bearer auth. (Self-hosted needs no key.)
            self.session.headers["Authorization"] = f"Bearer {cfg.anakin_api_key}"

    # -- single page --------------------------------------------------------
    def scrape(self, url: str, use_browser: bool | None = None) -> Page:
        payload = {
            "url": url,
            "useBrowser": self.cfg.use_browser if use_browser is None else use_browser,
        }
        try:
            r = self.session.post(
                f"{self.base}/v1/scrape", json=payload, timeout=self.cfg.scrape_timeout
            )
            r.raise_for_status()
            data = r.json()
        except requests.RequestException as e:
            raise ScrapeError(f"scrape failed for {url}: {e}") from e

        markdown = (data.get("markdown") or "").strip()
        html = data.get("html") or data.get("cleanedHtml") or ""
        if not markdown and not html:
            raise ScrapeError(f"empty result for {url}")
        return Page(url=url, markdown=markdown, html=html)

    def health(self) -> bool:
        try:
            r = self.session.get(f"{self.base}/health", timeout=5)
            return r.ok
        except requests.RequestException:
            return False

    # -- discovery ----------------------------------------------------------
    def discover(self, base_url: str, max_pages: int) -> list[str]:
        """Return a bounded, ordered list of doc URLs under base_url.

        Strategy: sitemap.xml first (fast + complete for most docs sites),
        then fall back to crawling links out of the scraped base page.
        """
        urls = self._from_sitemap(base_url, max_pages)
        if len(urls) < 3:  # sitemap missing / unhelpful -> crawl links instead
            urls = self._from_links(base_url, max_pages)
        # Always include the entry URL itself.
        if base_url not in urls:
            urls.insert(0, base_url)
        return urls[:max_pages]

    def _from_sitemap(self, base_url: str, max_pages: int) -> list[str]:
        parsed = up.urlparse(base_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        path_prefix = parsed.path.rstrip("/")
        candidates = [f"{origin}/sitemap.xml", f"{origin}/sitemap_index.xml"]
        found: list[str] = []
        for sm in candidates:
            try:
                r = requests.get(sm, timeout=15, headers={"User-Agent": "docpilot/0.1"})
                if not r.ok or "xml" not in r.headers.get("content-type", "") and "<urlset" not in r.text and "<sitemapindex" not in r.text:
                    continue
                found.extend(self._parse_sitemap(r.text, origin, path_prefix, max_pages))
            except requests.RequestException:
                continue
            if found:
                break
        # de-dupe, keep order
        seen: set[str] = set()
        out: list[str] = []
        for u in found:
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out

    def _parse_sitemap(self, xml_text: str, origin: str, path_prefix: str, max_pages: int) -> list[str]:
        urls: list[str] = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return urls
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        # sitemap index -> recurse one level
        for sm in root.findall(".//s:sitemap/s:loc", ns):
            if sm.text:
                try:
                    rr = requests.get(sm.text.strip(), timeout=15, headers={"User-Agent": "docpilot/0.1"})
                    if rr.ok:
                        urls.extend(self._parse_sitemap(rr.text, origin, path_prefix, max_pages))
                except requests.RequestException:
                    pass
            if len(urls) >= max_pages:
                return urls[:max_pages]
        # plain urlset
        for loc in root.findall(".//s:url/s:loc", ns):
            if loc.text:
                u = loc.text.strip()
                if u.startswith(origin) and (not path_prefix or path_prefix in u):
                    urls.append(u)
            if len(urls) >= max_pages:
                break
        return urls[:max_pages]

    def _from_links(self, base_url: str, max_pages: int) -> list[str]:
        """Scrape the entry page and follow same-section internal links one level deep."""
        try:
            page = self.scrape(base_url)
        except ScrapeError:
            return [base_url]
        parsed = up.urlparse(base_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        path_prefix = parsed.path.rstrip("/").rsplit("/", 1)[0] or parsed.path.rstrip("/")
        links: list[str] = []
        if page.html:
            soup = BeautifulSoup(page.html, "html.parser")
            for a in soup.find_all("a", href=True):
                u = up.urljoin(base_url, a["href"]).split("#")[0].rstrip("/")
                if u.startswith(origin) and (path_prefix in u) and u not in links:
                    links.append(u)
        seen = {base_url}
        out = [base_url]
        for u in links:
            if u not in seen:
                seen.add(u)
                out.append(u)
            if len(out) >= max_pages:
                break
        return out
