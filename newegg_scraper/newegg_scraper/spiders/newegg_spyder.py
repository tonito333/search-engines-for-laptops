import scrapy
import requests
import datetime
from typing import Optional, Dict, Any, Generator


class NeweggCrawlerSpider(scrapy.Spider):
    """
    Scrapy spider to crawl laptops from Newegg.
    """
    name = "newegg"
    start_urls = ["https://www.newegg.com/p/pl?N=100017489&page=1"]

    custom_settings = {
        "FEEDS": {
            "data/newegg.json": {"format": "json", "overwrite": True, "encoding": "utf-8"}
        },
    }

    usd_to_eur: Optional[float] = None
    last_update: Optional[datetime.date] = None

    def get_exchange_rate(self) -> float:
        """
        Fetch the current GBP → EUR exchange rate.
        Returns 0.8573 as a default if the request fails.
        """
        today = datetime.date.today()
        if self.usd_to_eur is None or self.last_update != today:
            try:
                url = "https://open.er-api.com/v6/latest/USD"
                resp = requests.get(url, timeout=5)
                resp.raise_for_status()
                data = resp.json()
                self.usd_to_eur = float(data.get("rates", {}).get("EUR", 0.8573))
                self.last_update = today
            except Exception as e:
                self.logger.error(f"Error fetching exchange rate: {e}")
                self.usd_to_eur = 0.8573
        return self.usd_to_eur

    def parse_product(self, product: scrapy.Selector, rate: float) -> Optional[Dict[str, Any]]:
        """
        Parse a single product and return a dictionary with prices and links.
        """
        price_whole: Optional[str] = product.css("li.price-current strong::text").get()
        if not price_whole:
            return None  # No price available (COMING SOON)

        price_fraction: str = product.css("li.price-current sup::text").get() or "00"
        price_str = f"{price_whole.replace(',', '')}{price_fraction}"

        try:
            price_usd = float(price_str)
            price_eur = round(price_usd * rate, 2)
        except ValueError:
            return None

        return {
            "name": product.css("a.item-title::text").get(),
            "price_site": price_usd,
            "price": price_eur,
            "link": product.css("a.item-title::attr(href)").get(),
            "image": product.css("img::attr(src)").get(),
            "source": "Newegg"
        }

    def parse(self, response: scrapy.http.Response) -> Generator[Dict[str, Any], None, None]:
        """
        Parse the main page and follow pagination links.
        """
        rate = self.get_exchange_rate()
        products = response.css("div.item-cell")

        # Use generator expression for Pythonic iteration
        for product_data in (self.parse_product(p, rate) for p in products):
            if product_data:
                yield product_data

        # Follow the "Next" page link if exists
        next_page = response.css('a.btn[title="Next"]::attr(href)').get()
        if next_page:
            yield response.follow(next_page, callback=self.parse)
