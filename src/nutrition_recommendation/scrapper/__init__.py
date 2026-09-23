from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
from selenium import webdriver
from nutrition_recommendation.scrapper.web_scrapper import (
        navigate_to_search_page,
        open_browser,
)

def main() -> None:
    drivers = []
    try:
        drivers = [webdriver.Chrome() for _ in range(3)]
        with ThreadPoolExecutor(max_workers=3) as executor:
            executor.submit(
                open_browser,
                drivers[0],
                lambda d: navigate_to_search_page(d, (0, 382)),
            )
            executor.submit(
                open_browser,
                drivers[1],
                lambda d: navigate_to_search_page(d, (382, 764)),
            )
            executor.submit(
                open_browser,
                drivers[2],
                lambda d: navigate_to_search_page(d, (764, 1146)),
            )
            # executor.submit(open_browser, drivers[1], lambda d: navigate_to_search_page(d, (2, 4)))
    except Exception as exc:  # pragma: no cover - runtime browser startup failure
        print(f"Errors when opening browsers {exc}")
        if drivers:
            for driver in drivers:
                driver.close()
        sys.exit(1)

if __name__ == "__main__":
    main()


