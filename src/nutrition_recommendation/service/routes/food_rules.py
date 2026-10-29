from typing import List, Dict, Set, Tuple

class AllergenRuleEngine:
    def __init__(self):
        # Default hierarchy of allergens and their derivatives
        self.taxonomy_hierarchy: Dict[str, Set[str]] = {
            "dairy": {"Serealia", "whey", "casein", "lactose", "butter", "cheese"},
            "nuts": {"Kacang-kacangan", "almond", "walnut", "cashew", "hazelnut"},
            "gluten": {"wheat", "barley", "rye", "malt"}
        }

    def _expand_user_allergens(self, user_base_allergens: List[str]) -> Set[str]:
        """Aturan 1 (Forward Chaining): Perluas alergen user berdasarkan taksonomi hierarki."""
        expanded = set(user_base_allergens)
        for allergen in user_base_allergens:
            if allergen in self.taxonomy_hierarchy:
                expanded.update(self.taxonomy_hierarchy[allergen])
        return expanded

    #to check if the food is safe for the user based on their allergens
    def evaluate_food(self, food_item: Dict, user_base_allergens: List[str]) -> Tuple[bool, str]:
      
        all_user_allergens = self._expand_user_allergens(user_base_allergens)
        
        food_tags: Set[str] = set(food_item.get("tags", []))
        food_ingredients_text: str = food_item.get("ingredients_text", "").lower()

        # Check if any of the food tags match the user's allergens
        direct_matches = food_tags.intersection(all_user_allergens)
        if direct_matches:
            return False, f"Tidak aman: Mengandung tag terlarang {list(direct_matches)}"

        # Check if any of the food ingredients text contains the user's allergens
        for allergen in all_user_allergens:
            if allergen in food_ingredients_text:
                return False, f"Tidak aman: Teks komposisi menyebutkan '{allergen}'"

        return True, "Aman dikonsumsi"

# Example usage
engine = AllergenRuleEngine()

user_allergens = ["dairy"] # User has a base allergen of dairy, which should expand to include its derivatives like whey, casein, etc.
food_sample = {
    "id": 101,
    "name": "Whey Protein Shake",
    "tags": ["protein", supplement], # The tags do not directly include "dairy", but the ingredients text does.
    "ingredients_text": "isolate whey protein, cocoa, stevia"
}

is_safe, reason = engine.evaluate_food(food_sample, user_allergens)
print(f"Hasil: {is_safe} ({reason})")
# Expected output: Hasil: False (Tidak aman: Teks komposisi menyebutkan 'whey') 