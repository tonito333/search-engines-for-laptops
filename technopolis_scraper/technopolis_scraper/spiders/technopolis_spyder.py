import scrapy
from typing import Optional, Dict, Any, Generator


class TechnopolisSpider(scrapy.Spider):
    """
    Scrapy spider to crawl laptops from Technopolis.
    """
    name = "technopolis"
    allowed_domains = ["technopolis.bg"]
    start_urls = [
        "https://www.technopolis.bg/bg/Kompjutri-i-periferija/Laptopi/c/P11010101"
    ]

    custom_settings = {
        "FEEDS": {
            "data/technopolis.json": {"format": "json", "overwrite": True, "encoding": "utf-8"}
        }
    }

    def parse_product(self, product: scrapy.Selector) -> Optional[Dict[str, Any]]:
        """
        Parse a single product and return a dictionary with prices and links.
        """
        name: Optional[str] = product.css("a.product-box__title-link::text").get()
        price_raw: Optional[str] = product.css("span.product-box__price-value::text").get()
        link: Optional[str] = product.css("a.product-box__title-link::attr(href)").get()
        image: Optional[str] = product.css("img::attr(src)").get()

        if not name or not price_raw:
            return None

        try:
            price_lev: float = round(
                float(price_raw.strip().replace(" ", "").replace(",", ".")), 2
            )
            price_eur: float = round(price_lev / 1.95583, 2)
        except ValueError:
            return None

        return {
            "name": name.strip(),
            "price_site": price_lev,
            "price": price_eur,
            "link": self.start_urls[0].join(link) if link else None,
            "image": image,
            "source": "technopolis"
        }

    def parse(self, response: scrapy.http.Response) -> Generator[Dict[str, Any], None, None]:
        """
        Parse the main page and follow pagination links.
        """
        products = response.css("li.list-item")

        # Use generator expression for Pythonic iteration
        for product_data in (self.parse_product(p) for p in products):
            if product_data:
                yield product_data

        # Follow the next page link if exists
        next_page = response.css("a.next::attr(href)").get()
        if next_page:
            yield response.follow(next_page, callback=self.parse)
