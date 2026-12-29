"""Remotive remote-jobs scraper (BE-79).

This module intentionally uses the Python standard library for HTML parsing so
the scraper remains deterministic and does not add a new runtime dependency.
The parser supports synthetic fixtures and public listing HTML, while the
network fetcher uses the project's existing requests dependency.
"""

from html.parser import HTMLParser
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import requests

from automation.scrapers.base import (
    AccessDeniedError,
    BaseScraper,
    NetworkTimeoutError,
    RateLimitedError,
)
from automation.scrapers.normalizer import normalize_experience
from automation.scrapers.registry import register_scraper


class _Node:
    def __init__(
        self,
        tag: str,
        attrs: Optional[Dict[str, Optional[str]]] = None,
        parent: Optional["_Node"] = None,
    ) -> None:
        self.tag = tag
        self.attrs = attrs or {}
        self.parent = parent
        self.children: List["_Node"] = []
        self.text_parts: List[str] = []

    def text(self) -> str:
        pieces: List[str] = []

        def visit(node: "_Node") -> None:
            pieces.extend(node.text_parts)
            for child in node.children:
                visit(child)

        visit(self)
        return re.sub(r"\s+", " ", " ".join(pieces)).strip()

    def attr(self, name: str) -> str:
        value = self.attrs.get(name)
        return value.strip() if isinstance(value, str) else ""

    def classes(self) -> List[str]:
        return self.attr("class").lower().split()


class _DOMParser(HTMLParser):
    """A small forgiving DOM parser suitable for malformed HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("document")
        self.stack = [self.root]

    def handle_starttag(
        self,
        tag: str,
        attrs: List[tuple],
    ) -> None:
        attr_map = {name.lower(): value for name, value in attrs}
        node = _Node(tag.lower(), attr_map, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag.lower() not in {"area", "base", "br", "hr", "img", "input", "link", "meta"}:
            self.stack.append(node)

    def handle_startendtag(
        self,
        tag: str,
        attrs: List[tuple],
    ) -> None:
        attr_map = {name.lower(): value for name, value in attrs}
        node = _Node(tag.lower(), attr_map, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data: str) -> None:
        if data.strip():
            self.stack[-1].text_parts.append(data.strip())


def _walk(node: _Node) -> List[_Node]:
    nodes = [node]
    for child in node.children:
        nodes.extend(_walk(child))
    return nodes


def _clean_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


class RemotiveScraper(BaseScraper):
    """Scraper for Remotive public remote job listings."""

    def __init__(
        self,
        source_id: str = "remotive",
        base_url: str = "https://remotive.com/remote-jobs",
    ) -> None:
        super().__init__(source_id=source_id, base_url=base_url)

    def fetch(self, url: str) -> str:
        try:
            response = requests.get(
                url,
                timeout=20,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (compatible; "
                        "AI-Powered-CRM-Outreach-Automation/1.0)"
                    )
                },
            )
        except requests.Timeout as exc:
            raise NetworkTimeoutError(str(exc)) from exc
        except requests.RequestException as exc:
            raise NetworkTimeoutError(str(exc)) from exc

        if response.status_code == 429:
            raise RateLimitedError("Remotive returned HTTP 429")
        if response.status_code == 403:
            raise AccessDeniedError("Remotive returned HTTP 403")
        response.raise_for_status()
        return response.text

    def parse(self, content: str) -> List[Dict[str, Any]]:
        if not content or not content.strip():
            return []

        parser = _DOMParser()
        try:
            parser.feed(content)
            parser.close()
        except Exception:
            return []

        records: List[Dict[str, Any]] = []
        seen_urls = set()

        for anchor in (node for node in _walk(parser.root) if node.tag == "a"):
            href = anchor.attr("href")
            if not href or not re.search(r"/remote(?:-?jobs)?/", href, re.I):
                continue

            if re.search(r"/(?:category|tag|et-|cl-|join|job-alert)", href, re.I):
                continue

            card = self._find_card(anchor)
            card_text = card.text()
            title, anchor_company = self._title_and_company(anchor, card)
            if not title:
                continue

            source_url = urljoin("https://remotive.com", href)
            if source_url in seen_urls:
                continue
            seen_urls.add(source_url)

            organization_name = self._organization_name(card, anchor_company)
            description = self._description(card)
            experience_min, experience_max = self._experience(card_text)
            salary_text = self._salary(card)

            records.append(
                {
                    "organization_name": organization_name,
                    "title": title,
                    "description": description,
                    "experience_min": experience_min,
                    "experience_max": experience_max,
                    "salary_text": salary_text,
                    "location": "Remote",
                    "source_url": source_url,
                    "source_name": "remotive",
                }
            )

        return records

    def _find_card(self, anchor: _Node) -> _Node:
        card = anchor
        node = anchor.parent
        for _ in range(4):
            if node is None:
                break
            card = node
            classes = " ".join(node.classes())
            tag_id = (node.attr("id") or "").lower()
            if (
                node.tag in {"article", "li"}
                or "job" in classes
                or "listing" in classes
                or "job" in tag_id
            ):
                break
            node = node.parent
        return card

    def _title_and_company(
        self,
        anchor: _Node,
        card: _Node,
    ) -> tuple[Optional[str], Optional[str]]:
        candidates: List[_Node] = []
        for node in _walk(card):
            if node.tag in {"h1", "h2", "h3", "h4"}:
                candidates.append(node)
        candidates.append(anchor)

        for node in candidates:
            text = node.text()
            if not text:
                continue
            text = re.sub(r"\bview job\b.*$", "", text, flags=re.I).strip(" •-|")
            if "•" in text:
                title, company = (part.strip() for part in text.split("•", 1))
                title = re.sub(r"\b(Remote)\b$", "", title, flags=re.I).strip()
                company = re.split(
                    r"\b(?:\d+\s*(?:-|–|—|to)\s*\d+\s*(?:yrs?|years?)|we are|responsibilities|requirements)\b",
                    company,
                    maxsplit=1,
                    flags=re.I,
                )[0].strip()
                if title:
                    return title, company or None
            if " - " in text:
                title, company = (part.strip() for part in text.split(" - ", 1))
                if title:
                    return title, company or None
            if text.lower() not in {"view job", "apply", "remote"}:
                return re.sub(r"\s+", " ", text).strip(), None
        return None, None

    def _organization_name(
        self,
        card: _Node,
        anchor_company: Optional[str],
    ) -> Optional[str]:
        for node in _walk(card):
            attributes = " ".join(
                [
                    node.attr("itemprop"),
                    node.attr("class"),
                    node.attr("data-company"),
                ]
            ).lower()
            if "company" in attributes or "organization" in attributes:
                value = node.attr("data-company") or node.text()
                value = _clean_optional(value)
                if value:
                    return value
        return _clean_optional(anchor_company)

    def _description(self, card: _Node) -> Optional[str]:
        for node in _walk(card):
            attributes = " ".join(
                [node.attr("itemprop"), node.attr("class"), node.attr("name")]
            ).lower()
            if "description" in attributes:
                return _clean_optional(node.text())
        for node in _walk(card):
            if node.tag == "p":
                value = _clean_optional(node.text())
                if value and len(value) >= 40:
                    return value
        return None

    def _experience(self, card_text: str) -> tuple[Optional[int], Optional[int]]:
        normalized = normalize_experience(card_text)
        if normalized is not None:
            return normalized

        experience_match = re.search(
            r"(\d+)\s*(?:-|to)\s*(\d+)\s*(?:\+?\s*)?(?:yrs?|years?)",
            card_text,
            re.I,
        )
        if experience_match:
            minimum = int(experience_match.group(1))
            maximum = int(experience_match.group(2))
            if minimum <= maximum:
                return minimum, maximum

        return None, None

    def _salary(self, card: _Node) -> Optional[str]:
        for node in _walk(card):
            attributes = " ".join(
                [node.attr("itemprop"), node.attr("class"), node.attr("name")]
            ).lower()
            if any(word in attributes for word in ("salary", "pay", "compensation")):
                value = _clean_optional(node.text())
                if value:
                    return value

        card_text = card.text()
        salary_match = re.search(
            r"(?:usd|eur|gbp|cad|aud|[$€£₹]\s*)"
            r"[0-9][0-9,.\s]*(?:[kK]|thousand)?"
            r"(?:\s*(?:-|–|—|to)\s*(?:usd|eur|gbp|cad|aud|[$€£₹]\s*)?"
            r"[0-9][0-9,.\s]*(?:[kK]|thousand)?"
            r"(?:\s*/?\s*(?:hour|month|year|annum))?)",
            card_text,
            re.I,
        )
        if salary_match:
            return re.sub(r"\s+", " ", salary_match.group(0)).strip(" ,")
        return None


register_scraper("remotive", RemotiveScraper)
