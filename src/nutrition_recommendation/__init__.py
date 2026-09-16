from concurrent.futures import ThreadPoolExecutor
import sys
from selenium import webdriver
from scrapper.web_scrapper import navigate_to_search_page, open_browser

if __name__ == "__main__":
    '''
    TODO Create Worker Threads for concurrently run the action for each browser
    '''
    drivers = []
    try:
        drivers = [webdriver.Chrome() for _ in range(1)]
        with ThreadPoolExecutor(max_workers=3) as executor:
            executor.submit(open_browser, drivers[0], lambda d: navigate_to_search_page(d, (0, 2)))
            # executor.submit(open_browser, drivers[1], lambda d: navigate_to_search_page(d, (2, 4)))
    except Exception as e:
        print(f"Errors when opening browsers {e}")
        if len(drivers) > 0:
            for driver in drivers:
                driver.close()

        sys.exit(1)
