"""
PikVaidya AI — Live Internet Research & Verified Information Retrieval
======================================================================
Automatically detects knowledge gaps or time-sensitive agricultural queries
(government schemes, mandi prices, unregistered crops, missing local KB facts),
retrieves evidence asynchronously from authoritative Indian agricultural sources
first (ICAR, MoA&FW, Maharashtra Krishi, MPKV, VNMKV, PDKV, TNAU, IMD, CIBRC),
sanitizes against prompt injection and PII leakage, verifies dates/conflicts,
caches results with timestamps, and never fabricates citations or URLs.
"""

from datetime import datetime, timezone
from html.parser import HTMLParser
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

import httpx

logger = logging.getLogger(__name__)

# Tier 1: Official Indian agricultural institutions, universities & registries
TIER1_AUTHORITATIVE_DOMAINS: Dict[str, str] = {
    "icar.org.in": "ICAR (Indian Council of Agricultural Research)",
    "kvk.icar.gov.in": "ICAR Krishi Vigyan Kendra Portal",
    "agricoop.nic.in": "Ministry of Agriculture & Farmers Welfare, Govt. of India",
    "agricoop.gov.in": "Ministry of Agriculture & Farmers Welfare, Govt. of India",
    "agriwelfare.gov.in": "Ministry of Agriculture & Farmers Welfare, Govt. of India",
    "farmer.gov.in": "Farmers' Portal, Govt. of India",
    "krishi.maharashtra.gov.in": "Maharashtra Department of Agriculture",
    "mahadbt.maharashtra.gov.in": "MahaDBT Agriculture Portal, Govt. of Maharashtra",
    "mpkv.ac.in": "MPKV Rahuri (Mahatma Phule Krishi Vidyapeeth)",
    "vnmkv.ac.in": "VNMKV Parbhani (Vasantrao Naik Marathwada Krishi Vidyapeeth)",
    "pdkv.ac.in": "Dr. PDKV Akola (Panjabrao Deshmukh Krishi Vidyapeeth)",
    "agritech.tnau.ac.in": "TNAU Agritech Portal",
    "tnau.ac.in": "Tamil Nadu Agricultural University (TNAU)",
    "mausam.imd.gov.in": "India Meteorological Department (IMD)",
    "imd.gov.in": "India Meteorological Department (IMD)",
    "cibrc.nic.in": "Central Insecticides Board & Registration Committee (CIBRC)",
    "ppqs.gov.in": "Directorate of Plant Protection, Quarantine & Storage",
    "enam.gov.in": "e-NAM National Agriculture Market",
    "agmarknet.gov.in": "AGMARKNET Agricultural Marketing Information Network",
    "soilhealth.dac.gov.in": "Soil Health Card Portal, Govt. of India",
    "pmkisan.gov.in": "PM-KISAN Portal, Govt. of India",
    "pmfby.gov.in": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
}

TIER2_SCIENTIFIC_DOMAINS: Dict[str, str] = {
    "fao.org": "Food and Agriculture Organization (FAO)",
    "sciencedirect.com": "ScienceDirect Peer-Reviewed Journal",
    "springer.com": "Springer Peer-Reviewed Research",
    "nature.com": "Nature Scientific Publishing",
    "ncbi.nlm.nih.gov": "NCBI / PubMed Scientific Literature",
    "cabidigitallibrary.org": "CABI Plantwise / Crop Protection Compendium",
}

BLOCKED_UNTRUSTED_DOMAINS = (
    "blogspot.",
    "wordpress.",
    "whatsapp.",
    "facebook.",
    "instagram.",
    "youtube.",
    "youtu.be",
    "quora.com",
    "reddit.com",
    "pinterest.",
    "twitter.com",
    "x.com",
    "tiktok.com",
)

TIME_SENSITIVE_MARKERS = (
    "scheme", "yojana", "subsidy", "pm-kisan", "pmkisan", "pmfby", "mahadbt",
    "insurance", "bima", "योजना", "अनुदान", "सब्सिडी", "विमा", "पीक विमा",
    "mandi", "market price", "msp", "bhav", "rate today", "बाजारभाव", "मंडी भाव", "दर",
    "alert", "warning", "forecast", "इशारा", "चेतावनी",
)

AGRI_DOMAIN_MARKERS = (
    "crop", "farm", "farmer", "soil", "seed", "sow", "plant", "spacing", "fertilizer",
    "manure", "urea", "npk", "drip", "irrigat", "water", "rain", "weather", "harvest",
    "yield", "leaf", "leaves", "stem", "root", "blight", "rot", "rust", "mosaic", "spot",
    "pest", "insect", "fungus", "fungicide", "pesticide", "herbicide", "spray", "weed",
    "sugarcane", "tomato", "onion", "soybean", "cotton", "wheat", "rice", "banana", "grape",
    "pomegranate", "turmeric", "ginger", "maize", "gram", "chilli", "kvk", "icar", "mpkv",
    "पीक", "शेत", "माती", "बियाणे", "लागवड", "खत", "पाणी", "हवामान", "काढणी", "उत्पादन",
    "पान", "रोग", "कीड", "फवारणी", "औषध", "ऊस", "टोमॅटो", "कांदा", "सोयाबीन", "डाळिंब",
    "फसल", "खेत", "मिट्टी", "बीज", "बुवाई", "खाद", "सिंचाई", "मौसम", "कटाई", "उपज",
    "पत्ती", "रोग", "कीट", "छिड़काव", "दवा", "गन्ना", "टमाटर", "प्याज", "सोयाबीन",
    "usa", "kanda", "shet", "khat", "pani", "lagvad", "pyaj", "ganna", "khad",
)

PII_PATTERNS = (
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b"),
    re.compile(r"\b(?:token|password|secret|api[_-]?key)\s*[:=]\s*\S+", re.IGNORECASE),
)

PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"(?:system|assistant|developer)\s*:", re.IGNORECASE),
    re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL),
    re.compile(r"jailbreak|reveal\s+your\s+prompt|exfiltrate", re.IGNORECASE),
)


class _DDGResultParser(HTMLParser):
    """Lightweight stdlib HTML parser for DuckDuckGo HTML search results."""

    def __init__(self) -> None:
        super().__init__()
        self.results: List[Dict[str, str]] = []
        self._in_title = False
        self._in_snippet = False
        self._cur_title: List[str] = []
        self._cur_snippet: List[str] = []
        self._cur_href: str = ""

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        attr_map = dict(attrs)
        cls = attr_map.get("class") or ""
        if tag == "a" and "result__a" in cls:
            self._in_title = True
            self._cur_title = []
            self._cur_href = attr_map.get("href") or ""
        elif tag in ("a", "div", "span") and "result__snippet" in cls:
            self._in_snippet = True
            self._cur_snippet = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title:
            self._in_title = False
        elif tag in ("a", "div", "span") and self._in_snippet:
            self._in_snippet = False
            title = "".join(self._cur_title).strip()
            snippet = "".join(self._cur_snippet).strip()
            href = self._extract_real_url(self._cur_href)
            if title and href:
                self.results.append({"title": title, "url": href, "snippet": snippet})
            self._cur_title = []
            self._cur_snippet = []
            self._cur_href = ""

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._cur_title.append(data)
        elif self._in_snippet:
            self._cur_snippet.append(data)

    @staticmethod
    def _extract_real_url(href: str) -> str:
        if "uddg=" in href:
            parsed = urlparse(href)
            qs = parse_qs(parsed.query)
            if "uddg" in qs and qs["uddg"]:
                return unquote(qs["uddg"][0])
        if href.startswith("//"):
            return f"https:{href}"
        return href


class LiveAgriculturalWebResearcher:
    """Asynchronous, source-verified live web research engine for PikVaidya AI."""

    def __init__(self) -> None:
        self._cache: Dict[str, Tuple[float, float, Dict[str, Any]]] = {}
        self.cache_hits: int = 0
        self.cache_misses: int = 0

    @classmethod
    def should_trigger_research(
        cls,
        query: str,
        rag_data: Optional[Dict[str, Any]] = None,
        agronomy_reply: Optional[str] = None,
        unsupported_crop: Optional[str] = None,
    ) -> Tuple[bool, str, bool]:
        """
        Determines whether live internet research is needed.
        Returns (should_trigger, reason, is_time_sensitive).
        """
        q_l = (query or "").strip().lower()
        if not q_l or len(q_l.split()) < 2:
            return False, "query_too_short", False

        is_time_sensitive = any(tok in q_l for tok in TIME_SENSITIVE_MARKERS)
        if is_time_sensitive:
            return True, "time_sensitive_or_dynamic_topic", True

        if agronomy_reply:
            return False, "covered_by_verified_agronomy_kb", False

        if unsupported_crop:
            return True, f"crop_outside_local_models:{unsupported_crop}", False

        if not any(tok in q_l for tok in AGRI_DOMAIN_MARKERS):
            return False, "out_of_domain_non_agricultural", False

        if not isinstance(rag_data, dict) or not rag_data.get("is_grounded"):
            return True, "missing_or_insufficient_local_kb", False

        return False, "covered_by_local_rag_kb", False

    @staticmethod
    def sanitize_outbound_query(query: str, crop: Optional[str] = None, district: Optional[str] = None) -> str:
        """Strips any PII, credentials, or private identifiers before external search."""
        cleaned = query or ""
        for pat in PII_PATTERNS:
            cleaned = pat.sub("", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        parts = [cleaned]
        if crop and crop.lower() not in cleaned.lower():
            parts.append(crop)
        if district and district.lower() not in cleaned.lower():
            parts.append(district)
        if "india" not in cleaned.lower() and "maharashtra" not in cleaned.lower():
            parts.append("Maharashtra India agriculture")
        return " ".join(p for p in parts if p)[:220]

    @staticmethod
    def sanitize_web_text(text: str) -> str:
        """Strips HTML tags and blocks prompt-injection directives from fetched web content."""
        if not text:
            return ""
        no_tags = re.sub(r"<[^>]+>", " ", text)
        for pat in PROMPT_INJECTION_PATTERNS:
            no_tags = pat.sub("[filtered]", no_tags)
        return re.sub(r"\s+", " ", no_tags).strip()[:600]

    @classmethod
    def classify_source(cls, url: str, title: str = "") -> Tuple[bool, str, str]:
        """
        Classifies a URL into:
        - (False, 'blocked', 'Untrusted Source') for social/blog domains
        - (True, 'tier1_authoritative', org) for ICAR/Gov/SAU/IMD/CIBRC
        - (True, 'tier2_scientific', org) for peer-reviewed/FAO
        - (True, 'tier3_unverified_general', domain) for other public web sites
        """
        host = (urlparse(url).netloc or "").lower().lstrip("www.")
        if not host:
            return False, "blocked", "Invalid URL"

        for blocked in BLOCKED_UNTRUSTED_DOMAINS:
            if blocked in host:
                return False, "blocked", f"Blocked untrusted domain ({host})"

        for dom, org in TIER1_AUTHORITATIVE_DOMAINS.items():
            if host == dom or host.endswith(f".{dom}"):
                return True, "tier1_authoritative", org

        if host.endswith(".gov.in") or host.endswith(".nic.in") or host.endswith(".ac.in"):
            return True, "tier1_authoritative", f"Government / Agricultural University ({host})"

        for dom, org in TIER2_SCIENTIFIC_DOMAINS.items():
            if host == dom or host.endswith(f".{dom}"):
                return True, "tier2_scientific", org

        return True, "tier3_unverified_general", host

    @staticmethod
    def extract_publication_year(text: str, url: str = "") -> Optional[int]:
        years = [int(y) for y in re.findall(r"\b(20[0-2]\d|199\d)\b", f"{text} {url}")]
        return max(years) if years else None

    @classmethod
    def verify_and_compare_results(
        cls,
        raw_results: List[Dict[str, Any]],
        crop: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Filters untrusted sources, checks publication dates, checks crop relevance,
        and detects conflicting numeric recommendations across sources.
        """
        authoritative_sources: List[Dict[str, Any]] = []
        general_sources: List[Dict[str, Any]] = []
        rejected_sources: List[str] = []
        outdated_sources: List[str] = []
        extracted_numbers: List[float] = []

        for item in raw_results:
            url = str(item.get("url") or "").strip()
            title = cls.sanitize_web_text(str(item.get("title") or ""))
            snippet = cls.sanitize_web_text(str(item.get("snippet") or ""))
            if not url or not title:
                continue

            allowed, tier, org = cls.classify_source(url, title)
            if not allowed:
                rejected_sources.append(f"{org}: {url}")
                continue

            pub_year = item.get("publication_year") or cls.extract_publication_year(f"{title} {snippet}", url)
            is_outdated = bool(pub_year and pub_year < 2015)
            if is_outdated:
                outdated_sources.append(f"{title} ({pub_year})")

            crop_relevant = True
            if crop and crop.lower() not in f"{title} {snippet}".lower():
                crop_relevant = False

            # Track numeric quantities (e.g., kg/ha, quintal, Rs) to detect wide contradictions
            for num_str in re.findall(r"\b(\d+(?:\.\d+)?)\s*(?:kg|g|ml|l|litre|quintal|ton|rs|₹)\b", snippet, re.IGNORECASE):
                try:
                    extracted_numbers.append(float(num_str))
                except ValueError:
                    pass

            entry = {
                "title": title,
                "url": url,
                "snippet": snippet,
                "organization": org,
                "reliability_tier": tier,
                "publication_date": str(pub_year) if pub_year else "Date not specified",
                "is_outdated": is_outdated,
                "crop_relevant": crop_relevant,
            }
            if tier in ("tier1_authoritative", "tier2_scientific"):
                authoritative_sources.append(entry)
            else:
                general_sources.append(entry)

        has_conflict = False
        if len(extracted_numbers) >= 2:
            mn, mx = min(extracted_numbers), max(extracted_numbers)
            if mn > 0 and (mx / mn) >= 3.0:
                has_conflict = True

        # Prioritize fresh, crop-relevant Tier 1/2 sources
        authoritative_sources.sort(
            key=lambda s: (
                0 if s["reliability_tier"] == "tier1_authoritative" else 1,
                0 if not s["is_outdated"] else 1,
                0 if s["crop_relevant"] else 1,
            )
        )

        verified = [s for s in authoritative_sources if not s["is_outdated"]]
        if not verified and authoritative_sources:
            verified = authoritative_sources

        return {
            "verified_sources": verified[:4],
            "general_sources": general_sources[:2] if not verified else [],
            "rejected_sources": rejected_sources,
            "outdated_sources": outdated_sources,
            "has_conflict": has_conflict,
            "has_authoritative_evidence": bool(verified),
        }

    async def _fetch_search_results(self, search_query: str) -> List[Dict[str, Any]]:
        """Executes async HTTP search via Serper/Tavily if configured, else DuckDuckGo HTML."""
        serper_key = os.getenv("SERPER_API_KEY")
        tavily_key = os.getenv("TAVILY_API_KEY")

        async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
            if tavily_key:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": tavily_key,
                        "query": search_query,
                        "search_depth": "basic",
                        "max_results": 6,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return [
                    {
                        "title": r.get("title", ""),
                        "url": r.get("url", ""),
                        "snippet": r.get("content", ""),
                    }
                    for r in (data.get("results") or [])
                ]

            if serper_key:
                resp = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                    json={"q": search_query, "gl": "in", "num": 6},
                )
                resp.raise_for_status()
                data = resp.json()
                return [
                    {
                        "title": r.get("title", ""),
                        "url": r.get("link", ""),
                        "snippet": r.get("snippet", ""),
                    }
                    for r in (data.get("organic") or [])
                ]

            # Default zero-key fallback: DuckDuckGo HTML search
            resp = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": search_query},
                headers={"User-Agent": "PikVaidyaAI-AgriResearch/1.0"},
            )
            resp.raise_for_status()
            parser = _DDGResultParser()
            parser.feed(resp.text)
            return parser.results[:8]

    async def research(
        self,
        query: str,
        lang: str = "en",
        crop: Optional[str] = None,
        district: Optional[str] = None,
        is_time_sensitive: bool = False,
    ) -> Dict[str, Any]:
        """
        Runs the full live internet research + verification + caching pipeline.
        Never throws on network failure; returns structured limitation metadata.
        """
        sanitized_q = self.sanitize_outbound_query(query, crop=crop, district=district)
        ttl = 900.0 if is_time_sensitive else 3600.0
        cache_key = f"{sanitized_q.lower()}|{is_time_sensitive}"

        cached = self._cache.get(cache_key)
        if cached is not None:
            ts, c_ttl, payload = cached
            if (time.monotonic() - ts) < c_ttl:
                self.cache_hits += 1
                return payload
            self._cache.pop(cache_key, None)
        self.cache_misses += 1

        # Prioritize official Indian agricultural sites first
        auth_query = (
            f"{sanitized_q} (site:icar.org.in OR site:gov.in OR site:nic.in OR site:ac.in OR site:tnau.ac.in)"
        )
        raw_results: List[Dict[str, Any]] = []
        search_error: Optional[str] = None

        try:
            raw_results = await self._fetch_search_results(auth_query)
            if not raw_results:
                raw_results = await self._fetch_search_results(sanitized_q)
        except Exception as exc:
            logger.warning("Live agricultural web search failed: %s", exc)
            search_error = str(exc)

        verified_bundle = self.verify_and_compare_results(raw_results, crop=crop)
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        result = {
            "query_used": sanitized_q,
            "fetched_at": fetched_at,
            "is_time_sensitive": is_time_sensitive,
            "search_error": search_error,
            **verified_bundle,
        }

        if not search_error:
            if len(self._cache) >= 128:
                oldest = next(iter(self._cache))
                self._cache.pop(oldest, None)
            self._cache[cache_key] = (time.monotonic(), ttl, result)

        return result


live_web_researcher = LiveAgriculturalWebResearcher()
