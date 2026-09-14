from selenium import webdriver
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.common.exceptions import NoSuchElementException
from concurrent.futures import ThreadPoolExecutor
import os
import sys
import time
from collections.abc import Callable

DRIVER_COUNT = 3
MAXIMUM_WAITING_TIME = 15000

def find_element():
    raise NotImplementedError("")


def open_browser(driver: WebDriver, action: Callable[[WebDriver], None]):
        if(driver is None):
            raise Exception("Driver is not Available")

        driver.get("https://www.panganku.org/id-ID/cari_nutrisi")
    
        isLoaded = WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

        if(not isLoaded):
            raise Exception("DOM is Not Loaded")
        
        action(driver)

'''
Parameters:
    range; tuple contain 2 integers, 
            [0] starting index
            [1] stop
'''
def get_food_details(driver: WebDriver, loop_range: tuple[int, int]):
        rows = WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
                EC.presence_of_all_elements_located((By.XPATH, "//table[@id='data']//tbody/tr"))   
            )
        print(f'Suceeded load tables {len(rows)} datas found.')

        for i in range(*loop_range):
            row = driver.find_element(By.XPATH, f"//table[@id='data']//tbody/tr[{i + 1}]")
            time.sleep(3)
            row.click()
            food_details(driver)
            time.sleep(5)
            driver.back()

        print(f"DRIVER released: {int(time.time() * 1000)}")

        

def food_details(driver:   WebDriver):
    '''
    //*[@id="showtkpi"]/tbody (Macro Nutrition on food detail)
    //*[@id="showtkpi1"]/tbody (Micro Nutrition)
    '''
    base_path = lambda index: f"//*[@id='showtkpi{"" if index == 0 else index}']"

    tkpis = {}
    for i in range (2):
        tkpis[i] = len(WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
            EC.presence_of_all_elements_located((By.XPATH, f"{base_path(index=i)}//tr"))   
        ))
    
    tkpi_rows_length, tkpi1_rows_length =  tkpis[0], tkpis[1]

    for i in range (tkpi_rows_length):
        '''
        TODO: get element 
        '''
        try:
            element = driver.find_element(By.XPATH, f"{base_path(0)}/tbody/tr[{i+1}]/td[2]")

            #Take value from td and sanitized it
            macro_value, unit_macro = element.text.split()[1], element.text.split()[2]
            
            #TODO Inserting to Table 
            
        except NoSuchElementException as e:
            pass
            

def navigate_to_search_page(driver: WebDriver, loop_range: tuple[int,int]):
    print(f"entering SEARCH: {int(time.time() * 1000)}")
    action_btn = driver.find_elements(By.XPATH, "/html/body/div/main/div/div/div/section/div[1]/h4/a[1]")
    action_btn[0].click()

    filter_entry_btn = WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
                EC.presence_of_element_located((By.XPATH, "//*[@id='data_length']/label/select"))   
    )
    filter_entry_btn.click()

    entry_values = Select(filter_entry_btn)
    entry_values.select_by_visible_text("Semua")

    get_food_details(driver, loop_range)


if __name__ == "__main__":

    '''
    TODO Create Worker Threads for concurrently run the action for each browser
    '''
    try:
        drivers = [webdriver.Chrome() for _ in range(1)]
        with ThreadPoolExecutor(max_workers=3) as executor:
            executor.submit(open_browser, drivers[0], lambda d: navigate_to_search_page(d, (0, 2)))
            # executor.submit(open_browser, drivers[1], lambda d: navigate_to_search_page(d, (2, 4)))
    except Exception as e:
        print(f"errors when opening browsers {e}")
        # drivers[selected_driver].close()
        for driver in drivers:
            driver.close()
        sys.exit(1)
    
    sys.exit(1)
    

    




    # target_url = os.getenv("TARGET_URL")

    # if not target_url:
    #     print(
    #         "Error: ENV is not defined"
    #     )
    #     sys.exit(1)

    '''
    TODO Implement ThreadPoolExecutor for concurrent tasks
    '''
    # scan_rows(base_path=target_url,  selected_driver=1, loop_range=(1,3))

    # raise NotImplementedError("")
    # items = [1, 2,  3]
    # with ThreadPoolExecutor(max_workers=3) as executor:
    #     results = executor.map(fetch_data, items)
        
    # for result in results:
