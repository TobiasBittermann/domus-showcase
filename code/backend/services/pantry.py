"""Pantry: stock of the household's ingredients and household supplies.

Articles are `Ingredient` rows; the pantry adds how much is there and how fast
it is used. The current amount is not stored but follows from the stock at
`stock_at` and the usage rate, so it goes down by itself. A purchase adds to
what is left.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.calendar.calendar_models import Meal
from app.household.household_models import Household
from app.pantry.pantry_schemas import ConversionIn, PantryItemIn
from app.recipes import recipe_service as recipes
from app.recipes.recipe_models import Ingredient, IngredientConversion, IngredientKind, Recipe, Unit

_DAY_SECONDS = 24 * 60 * 60


def _decimal(value: float | None) -> Decimal | None:
    return Decimal(str(value)) if value is not None else None


def current_stock(ingredient: Ingredient, now: datetime) -> Decimal | None:
    """Amount there now; None if the stock is not tracked."""
    if ingredient.stock_quantity is None:
        return None
    if not ingredient.use_up_days or ingredient.usage_quantity is None or not ingredient.stock_at:
        return ingredient.stock_quantity
    elapsed_days = Decimal(max(0.0, (now - ingredient.stock_at).total_seconds()) / _DAY_SECONDS)
    used = ingredient.usage_quantity * elapsed_days / ingredient.use_up_days
    return max(Decimal(0), ingredient.stock_quantity - used)


def _set_stock(ingredient: Ingredient, quantity: Decimal | None, now: datetime) -> None:
    ingredient.stock_quantity = quantity
    ingredient.stock_at = now if quantity is not None else None
    ingredient.stock_full = quantity if quantity else None


def _apply(ingredient: Ingredient, data: PantryItemIn, *, update_stock: bool) -> None:
    now = datetime.now(UTC)
    usage = (_decimal(data.usage_quantity) or Decimal(1)) if data.use_up_days else None
    if not update_stock and (
        usage != ingredient.usage_quantity or data.use_up_days != ingredient.use_up_days
    ):
        # The new rate applies from now on: keep what is left, full level stays
        left = current_stock(ingredient, now)
        if left is not None:
            ingredient.stock_quantity = left
            ingredient.stock_at = now
    ingredient.kind = data.kind
    ingredient.default_unit = data.default_unit
    ingredient.usage_quantity = usage
    ingredient.use_up_days = data.use_up_days
    if update_stock:
        _set_stock(ingredient, _decimal(data.stock_quantity), now)
    _set_conversions(ingredient, data.conversions)


def _set_conversions(ingredient: Ingredient, conversions: list[ConversionIn]) -> None:
    """Updated in place by unit, so the unique (article, unit) never clashes."""
    existing = {c.unit: c for c in ingredient.conversions}
    wanted = {c.unit for c in conversions}
    ingredient.conversions = [c for c in ingredient.conversions if c.unit in wanted]
    for data in conversions:
        conversion = existing.get(data.unit)
        if conversion is None:
            conversion = IngredientConversion(unit=data.unit)
            ingredient.conversions.append(conversion)
        conversion.quantity = Decimal(str(data.quantity))
        conversion.target_unit = data.target_unit


def create_item(db: Session, household: Household, data: PantryItemIn) -> Ingredient:
    """Raises `recipes.DuplicateIngredientError` or `recipes.RecipeError` on a bad name."""
    ingredient = Ingredient(
        household_id=household.id, name=recipes.check_ingredient_name(db, household, data.name)
    )
    _apply(ingredient, data, update_stock=True)
    db.add(ingredient)
    db.commit()
    return ingredient


def update_item(
    db: Session, household: Household, ingredient: Ingredient, data: PantryItemIn
) -> Ingredient:
    """Raises `recipes.DuplicateIngredientError` or `recipes.RecipeError` on a bad name."""
    ingredient.name = recipes.check_ingredient_name(
        db, household, data.name, exclude_id=ingredient.id
    )
    _apply(ingredient, data, update_stock=data.update_stock)
    db.commit()
    return ingredient


def add_stock(ingredient: Ingredient, amount: Decimal | None = None) -> None:
    """Bought `amount` (in the article's unit): it adds to what is left.

    Without an amount, one usage quantity (or 1) was bought. An article whose
    stock was not tracked yet starts with the amount bought. Does not commit.
    """
    if amount is None or amount <= 0:
        amount = ingredient.usage_quantity or Decimal(1)
    now = datetime.now(UTC)
    _set_stock(ingredient, (current_stock(ingredient, now) or Decimal(0)) + amount, now)


def find_or_create(
    db: Session, household: Household, name: str, unit: Unit | None, kind: IngredientKind
) -> Ingredient | None:
    """The article of this name (case-insensitive), created if there is none yet,
    e.g. for a new entry of the shopping list. None for names too long for an
    article. Does not commit."""
    name = name.strip()
    if not name or len(name) > 100:
        return None
    existing = db.scalar(
        select(Ingredient).where(
            Ingredient.household_id == household.id,
            func.lower(Ingredient.name) == name.lower(),
        )
    )
    if existing is not None:
        return existing
    ingredient = Ingredient(household_id=household.id, name=name, default_unit=unit, kind=kind)
    db.add(ingredient)
    db.flush()
    return ingredient


def restock(db: Session, ingredient: Ingredient) -> Ingredient:
    """Bought one usage quantity (e.g. one pack)."""
    add_stock(ingredient)
    db.commit()
    return ingredient


# Units that can be converted: (family, factor to the family's base unit)
_CONVERTIBLE = {
    Unit.GRAM: ("mass", Decimal(1)),
    Unit.KILOGRAM: ("mass", Decimal(1000)),
    Unit.MILLILITER: ("volume", Decimal(1)),
    Unit.LITER: ("volume", Decimal(1000)),
}


def _convert(quantity: Decimal, unit: Unit | None, target: Unit | None) -> Decimal | None:
    """Same unit, or g/kg and ml/l among each other; None otherwise."""
    if unit == target:
        return quantity
    if unit in _CONVERTIBLE and target in _CONVERTIBLE:
        family, factor = _CONVERTIBLE[unit]
        target_family, target_factor = _CONVERTIBLE[target]
        if family == target_family:
            return quantity * factor / target_factor
    return None


def in_article_unit(quantity: Decimal, unit: Unit | None, ingredient: Ingredient) -> Decimal | None:
    """`quantity` in the article's unit: 0.5 kg is 500 for a stock in g; with
    "1 pack = 1 l" 2 packs are 2 l (and the other way round). None if the
    units do not fit."""
    target = ingredient.default_unit
    direct = _convert(quantity, unit, target)
    if direct is not None:
        return direct
    for c in ingredient.conversions:
        # Forward: unit → c.unit, times the quantity → c.target_unit → article unit
        x = _convert(quantity, unit, c.unit)
        if x is not None and (y := _convert(x * c.quantity, c.target_unit, target)) is not None:
            return y
        # Backward: unit → c.target_unit, divided by the quantity → c.unit → article unit
        x = _convert(quantity, unit, c.target_unit)
        if x is not None and (y := _convert(x / c.quantity, c.unit, target)) is not None:
            return y
    return None


def use_stock(ingredient: Ingredient, amount: Decimal, now: datetime) -> None:
    """Used `amount` (in the article's unit), e.g. for a cooked meal; the stock
    does not go below 0. The full level stays. Does not commit."""
    left = current_stock(ingredient, now)
    if left is None:
        return
    ingredient.stock_quantity = max(Decimal(0), left - amount)
    ingredient.stock_at = now


def deduct_past_meals(db: Session, today: date) -> int:
    """Takes the ingredients of the recipes planned before `today` from the
    pantry, scaled to the planned servings; each meal only once. Ingredients
    without quantity, without tracked stock or with a unit that does not fit
    are skipped. Returns the number of meals done."""
    meals = db.scalars(
        select(Meal)
        .join(Household, Household.id == Meal.household_id)
        .where(
            Meal.date < today,
            Meal.recipe_id.is_not(None),
            Meal.stock_deducted.is_(False),
            Household.deleted_at.is_(None),
        )
    ).all()
    now = datetime.now(UTC)
    for meal in meals:
        recipe = meal.recipe
        assert recipe is not None
        factor = Decimal(meal.servings or recipe.servings) / Decimal(recipe.servings)
        for line in recipe.ingredients:
            if line.quantity is None:
                continue
            amount = in_article_unit(line.quantity * factor, line.unit, line.ingredient)
            if amount is not None:
                use_stock(line.ingredient, amount, now)
        meal.stock_deducted = True
    db.commit()
    return len(meals)


def cook(db: Session, recipe: Recipe, servings: int) -> list[str]:
    """Cooked `recipe` for `servings`: its ingredients come off the pantry
    stock. Returns the names of tracked articles whose recipe unit does not fit
    the article's unit, so they were skipped."""
    factor = Decimal(servings) / Decimal(recipe.servings)
    now = datetime.now(UTC)
    skipped: list[str] = []
    for line in recipe.ingredients:
        ingredient = line.ingredient
        if line.quantity is None or ingredient.stock_quantity is None:
            continue
        amount = in_article_unit(line.quantity * factor, line.unit, ingredient)
        if amount is None:
            skipped.append(ingredient.name)
            continue
        use_stock(ingredient, amount, now)
    db.commit()
    return skipped
