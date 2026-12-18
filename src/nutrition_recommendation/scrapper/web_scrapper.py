import random
from sqlite3 import IntegrityError
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.common.exceptions import NoSuchElementException
import time
from collections.abc import Callable
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models.food import (
    AvailableTimes,
    FoodEntity,
    FoodGroupEntity,
    FoodTypeEntity,
)

DRIVER_COUNT = 3
MAXIMUM_WAITING_TIME = 5
REQUIRED_MACRO_NUTRITION_COUNT = 5

def find_element():
    raise NotImplementedError("")

def insert_food_safely(name: str, carbs: float, fibre: float, protein: float, fat: float, water:float, energy: int ,group_name: str, type_name: str):
    with SessionLocal() as session:
        try:
            with session.begin():
               
                # 1. Retrieve Group by name (must already exist)
                group = session.query(FoodGroupEntity).filter_by(name=group_name).first()
                if not group:
                    raise ValueError(f"Food Group '{group_name}' not found in the database!")

                # 2. Retrieve Type by name (must already exist)
                food_type = session.query(FoodTypeEntity).filter_by(name=type_name).first()
                if not food_type:
                    raise ValueError(f"Food Type '{type_name}' not found in the database!")

                # 3. Check if the food item already exists (prevents duplicates during concurrent inserts)
                existing_food = session.query(FoodEntity).filter_by(name=name).first()
                if existing_food:
                    print(f"Food item '{name}' already exists in the database, skipped.")
                    return existing_food

                # 4. Insert new Food using the retrieved IDs
                new_food = FoodEntity(
                    name=name,
                    carbs=carbs,
                    fibre=fibre,
                    protein=protein,
                    water=water,
                    fat=fat,
                    high_sugar=False,
                    total_calories=energy,
                    group_id=group.id,
                    type_id=food_type.id,
                    available_time=random.choice(tuple(AvailableTimes)),
                )
                session.add(new_food)
            
            print(f"Successfully saved food item: {name}")
            return new_food

        except IntegrityError as e:
            print(f"Concurrency conflict detected while saving '{name}': {e}")
            return None
        except ValueError as e:
            print(f"Validation failed: {e}")
            return None
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            raise

def get_foods(session, limit: int = 10, offset: int = 0):
    """Retrieve a list of food items with pagination."""
    return session.query(FoodEntity).order_by(FoodEntity.id).offset(offset).limit(limit).all()


def update_food_fibre_safely(food_id: int, fibre_value: float):
    with SessionLocal() as session:
        try:
            with session.begin():
                # 1. Retrieve the food item by ID
                food_item = session.query(FoodEntity).filter_by(id=food_id).first()
                if not food_item:
                    raise ValueError(f"Food item with ID '{food_id}' not found in the database!")

                # 2. Update the fibre value
                food_item.fibre = fibre_value
            
            print(f"Successfully updated fibre for food item ID {food_id} to {fibre_value}g")
            return food_item

        except IntegrityError as e:
            print(f"Concurrency conflict detected while updating fibre for food ID '{food_id}': {e}")
            return None
        except ValueError as e:
            print(f"Validation failed: {e}")
            return None
        except Exception as e:
            print(f"An unexpected error occurred: {e}")
            raise

def open_browser(driver: WebDriver, action: Callable[[WebDriver], None]):    
        driver.get("https://www.panganku.org/id-ID/semua_nutrisi")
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
            # time.sleep(3)
            row.click()
            food_details(driver)
            # add_fibre_to_foods(driver, food_id=i+1)
            
            # time.sleep(5)
            driver.back()

        print(f"DRIVER released: {int(time.time() * 1000)}")

        

def food_details(driver: WebDriver):
    '''
    //*[@id="showtkpi"]/tbody (Macro Nutrition on food detail)
    //*[@id="showtkpi1"]/tbody (Micro Nutrition)
    '''

    WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
            EC.presence_of_all_elements_located((By.XPATH, "//*[@id='print-area']/div[1]/section/div/div[2]/div/div[2]/table/tbody/tr"))   
        )
    
    food_name_path= "//*[@id='print-area']/div[1]/section/div/div[2]/div/div[2]/table/tbody/tr[2]/td[3]"
    food_group_path= "//*[@id='print-area']/div[1]/section/div/div[2]/div/div[2]/table/tbody/tr[5]/td[3]"
    food_type_path= "//*[@id='print-area']/div[1]/section/div/div[2]/div/div[2]/table/tbody/tr[6]/td[3]"
    print(f"Food Name: {driver.find_element(By.XPATH, food_name_path).text}, Food Type: {driver.find_element(By.XPATH, food_type_path).text}, Food Group: {driver.find_element(By.XPATH, food_group_path).text}")
    
    tkpis = {}
    tkpi_path = lambda index: f"//*[@id='showtkpi{"" if index == 0 else index}']"

    for i in range (2):
        tkpis[i] = len(WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
            EC.presence_of_all_elements_located((By.XPATH, f"{tkpi_path(index=i)}//tr"))   
        ))
    
    tkpi_rows_length, tkpi1_rows_length =  tkpis[0], tkpis[1]

    '''
    Gain all macronutrition/primary nutrition for each food in the following order:
    Water (gram), Energy (Kal), Protein (gram), Fat (gram), Carbs (gram), Ash (gram)
    '''
    macro_values = []
    for i in range (REQUIRED_MACRO_NUTRITION_COUNT):
        '''
        TODO: get element 
        '''
        try:
            macro_value_element = driver.find_element(By.XPATH, f"{tkpi_path(0)}/tbody/tr[{i+1}]/td[2]")
            macro_value_name = driver.find_element(By.XPATH, f"{tkpi_path(0)}/tbody/tr[{i+1}]/td[1]")
            #Take value from td and sanitized it
            macro_name, macro_value, unit_macro = macro_value_name.text.split()[0], macro_value_element.text.split()[1], macro_value_element.text.split()[2]
            if(macro_value == "-"):
                macro_value = 0.0
            else:
                macro_value = float(macro_value)
            print(f"Macro name: {macro_name}, Macro value: {macro_value}{unit_macro}")
            macro_values.append((macro_name, macro_value, unit_macro))
        except NoSuchElementException as e:
            # print(f"Element not found for macro nutrition at row {i+1}: {e}")
            continue

        except Exception as e:
            print(f"Error while extracting macro values: {e}")
            continue


        '''
            Macro name: Air, Macro value: 11.6g
            Macro name: Energi, Macro value: 513Kal
            Macro name: Protein, Macro value: 23.7g
            Macro name: Lemak, Macro value: 37.0g
            Macro name: Karbohidrat, Macro value: 21.3g
            Macro name: Serat, Macro value: 0.0g
            Macro name: Abu, Macro value: 6.4g IGNORED
        '''

    
    insert_food_safely(
        name=driver.find_element(By.XPATH, food_name_path).text,
        carbs= macro_values[4][1],
        fibre=add_fibre_to_foods(driver) or 0.0,
        protein= macro_values[2][1],
        fat= macro_values[3][1],
        water= macro_values[0][1],  
        energy= int(macro_values[1][1]),
        group_name=driver.find_element(By.XPATH, food_group_path).text,
        type_name=driver.find_element(By.XPATH, food_type_path).text
    )
def add_fibre_to_foods(driver: WebDriver) -> float | None:
        WebDriverWait(driver, MAXIMUM_WAITING_TIME).until(
            EC.presence_of_all_elements_located((By.XPATH, "//*[@id='print-area']/div[1]/section/div/div[2]/div/div[2]/table/tbody/tr"))   
        )

        fiber_value = '//*[@id="showtkpi"]/tbody/tr[6]/td[2]'
        try:
            fiber_element = driver.find_element(By.XPATH, fiber_value)
            fiber_text = fiber_element.text.split()[1]  # Assuming the format is "Fibre 5.0g"
            if fiber_text == "-":
                fiber_value_float = 0.0
            else:
                fiber_value_float = float(fiber_text)

            return fiber_value_float

        except NoSuchElementException:
            print("Fiber element not found")
            return None


    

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