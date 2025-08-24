import scrapy
import requests
from typing import Any, Dict, Generator, Optional


class LaptopsDirectSpider(scrapy.Spider):
    """
    Scrapy spider to crawl laptops from laptopsdirect
    """
    name = "laptopsdirect"
    start_urls = ["https://www.laptopsdirect.co.uk/ct/laptops-and-netbooks/laptops"]

    custom_settings = {
        "FEEDS": {
            "data/laptopsdirect.json": {
                "format": "json",
                "overwrite": True,
                "encoding": "utf-8"
            }
        }
    }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.processed_names: set[str] = set()
        self.exchange_rate: float = self.get_exchange_rate()

    def get_exchange_rate(self) -> float:
        """
        Fetch the current GBP → EUR exchange rate.
        Returns 1.16 as a default if the request fails.
        """
        try:
            url = "https://open.er-api.com/v6/latest/GBP"
            response = requests.get(url, timeout=5)
            response.raise_for_status()
            data = response.json()
            return float(data.get("rates", {}).get("EUR", 1.16))
        except Exception as e:
            self.logger.error(f"Error fetching exchange rate: {e}")
            return 1.16

    def parse_product(self, product: scrapy.Selector) -> Optional[Dict[str, Any]]:
        """
        Parse a single product and return a dictionary.
        """
        name: Optional[str] = product.css('a.offerboxtitle::text').get()
        if not name or name in self.processed_names:
            return None

        self.processed_names.add(name)
        price_text: Optional[str] = product.css('span[data-related="null"]::text').get()
        if not price_text:
            return None

        try:
            price_gbp: float = float(price_text.replace('£', '').replace(',', ''))
            price_eur: float = round(price_gbp * self.exchange_rate, 2)
        except ValueError:
            return None

        link: str = 'https://www.laptopsdirect.co.uk' + product.css('a.offerboxtitle::attr(href)').get()
        image: str = 'https://www.laptopsdirect.co.uk' + product.css('img.offerImage::attr(src)').get()

        return {
            'name': name,
            'price_site': price_gbp,
            'price': price_eur,
            'link': link,
            'image': image,
            'source': 'Laptopsdirect'
        }

    def parse(self, response: scrapy.http.Response) -> Generator[Dict[str, Any], None, None]:
        """
        Parse the main page and follow pagination links.
        """
        products = response.css('div.OfferBox')
        for product_dict in (self.parse_product(p) for p in products):
            if product_dict:
                yield product_dict

        # Follow the last pagination link if exists
        next_pages = response.css('ul.page-navigation li a.page-link::attr(href)').getall()
        if next_pages:
            last_link = next_pages[-1]
            if last_link:
                yield response.follow(last_link, callback=self.parse)
