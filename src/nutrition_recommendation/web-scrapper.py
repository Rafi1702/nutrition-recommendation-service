from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from concurrent.futures import ThreadPoolExecutor
import os
import sys


drivers = [webdriver.Chrome() for i in range(3)] 

'''
Parameters:
    range; tuple contain 2 integers, 
            [0] starting index
            [1] stop
'''
def scan_rows(base_path: string, selected_driver: int, loop_range: tuple[int, int]):
    try:
        drivers[selected_driver].get(target_url)
  
        WebDriverWait(driver, 15).until(
            EC.presence_of_all_elements_located((By.XPATH, "//table[@id='data']//tbody/tr"))   
        )

        for i in range(*loop_range):
            row = driver.find_elements(By.CSS_SELECTOR, f"//table[@id='data']//tbody/tr[{i + 1}]")
            row.click()

        print(f'Berhasil memuat {len(rows)} baris data.')
    except Exception as e:
        print(f"Something {e}")

def food_rows():
    '''
    //*[@id="showtkpi"]/tbody (Macro Nutrition on food detail)
    //*[@id="showtkpi1"]/tbody (Nutrisi dukungan)
    '''
    base_path = lambda index: f"//*[@id='showtkpi{index}']"

    tkpis = {}
    for i in range (2):
        item = "" if (i == 0) else i
        tkpis[i] = len(WebDriverWait(driver, 15).until(
            EC.presence_of_all_elements_located((By.XPATH, f"{base_path(index=item)}//tr"))   
        ))
    
    tkpi_rows_length, tkpi1_rows_length =  tkpis[0], tkpis[1]

    for i in range (tkpi_rows_length):
        '''
        TODO: get element 
        '''
    
if __name__ == "__main__":
    target_url = os.getenv("TARGET_URL")

    if not target_url:
        print(
            "Error: ENV is not defined"
        )
        sys.exit(1)

    '''
    TODO Implement ThreadPoolExecutor for concurrent tasks
    '''
    scan_rows(base_path=target_url,  selected_driver=1, loop_range=(1,3))

    raise NotImplementedError("")
    # items = [1, 2,  3]
    # with ThreadPoolExecutor(max_workers=3) as executor:
    #     results = executor.map(fetch_data, items)
        
    # for result in results:
