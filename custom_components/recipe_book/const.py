"""Konstanten für das Kochbuch."""

DOMAIN = "recipe_book"
STORAGE_KEY = "recipe_book.recipes"
STORAGE_VERSION = 1

EVENT_RECIPE_ADDED = "recipe_book_recipe_added"
EVENT_RECIPE_DELETED = "recipe_book_recipe_deleted"

SERVICE_ADD_FROM_INSTAGRAM = "add_from_instagram"
SERVICE_ADD_RECIPE = "add_recipe"
SERVICE_DELETE_RECIPE = "delete_recipe"

PANEL_URL = "kochbuch"
STATIC_URL = "/recipe_book_static"

DEFAULT_SERVINGS = 4
SERVICE_UPDATE_RECIPE = "update_recipe"
SERVICE_ADD_TO_TODO = "add_to_todo"

SERVICE_TRANSLATE_RECIPE = "translate_recipe"
TRANSLATABLE_LISTS = ("ingredients", "instructions")
TRANSLATABLE_TEXTS = ("title", "description")

MEAL_PLAN_SLOTS = 7
EVENT_UPDATED = "recipe_book_updated"
SERVICE_ADD_TO_PLAN = "add_to_meal_plan"
SERVICE_REMOVE_FROM_PLAN = "remove_from_meal_plan"
SERVICE_CLEAR_PLAN = "clear_meal_plan"
SERVICE_PLAN_TO_TODO = "meal_plan_to_todo"

SERVICE_ADD_CATEGORY = "add_category"
SERVICE_RENAME_CATEGORY = "rename_category"
SERVICE_DELETE_CATEGORY = "delete_category"
