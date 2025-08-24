import subprocess
from pathlib import Path
from threading import Lock
from datetime import datetime
import schedule
import time
from typing import List, Tuple

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

RUN_LOCK = Lock()

SPIDERS: List[Tuple[str, str]] = [
    ("newegg_scraper", "newegg"),
    ("laptopsdirect_scraper", "laptopsdirect"),
    ("technopolis_scraper", "technopolis"),
]


def get_output_file(spider_name: str) -> Path:
    """Generate the output file path for a given spider."""
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    return DATA_DIR / f"{spider_name}_{ts}.json"


def run_single_spider(project_dir: str, spider_name: str) -> bool:
    """
    Run a single Scrapy spider.
    Returns True on success, False on failure.
    """
    out_file = get_output_file(spider_name)
    print(f"{spider_name} results will be saved to {out_file}")

    cmd = ["scrapy", "crawl", spider_name, "-o", str(out_file), "-L", "INFO"]

    try:
        subprocess.run(cmd, cwd=project_dir, check=True)
        print(f"{spider_name} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"{spider_name} failed: {e}")
        return False


def run_spiders() -> None:
    """Run all spiders if no other run is currently in progress."""
    if not RUN_LOCK.acquire(blocking=False):
        print("Previous run still in progress, skipping this cycle")
        return

    print("Starting Scrapy spiders")
    try:
        results = [run_single_spider(proj, spider) for proj, spider in SPIDERS]
        if all(results):
            print("All spiders completed successfully")
        else:
            print("Some spiders failed")
    finally:
        RUN_LOCK.release()


def schedule_spiders(interval_hours: int = 6) -> None:
    """Set up a scheduler to run spiders periodically."""
    schedule.every(interval_hours).hours.do(run_spiders)


def main() -> None:
    print("Starting scheduler")
    run_spiders()  # Run immediately on start
    schedule_spiders()

    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    main()
