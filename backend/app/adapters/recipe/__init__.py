"""Recipe synthesis provider adapters."""

from app.adapters.recipe.base import RecipeSynthesisAdapter
from app.adapters.recipe.gemini_recipe import GeminiRecipeAdapter

__all__ = ["RecipeSynthesisAdapter", "GeminiRecipeAdapter"]
