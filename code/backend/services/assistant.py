"""Answers chat messages: asks the AI model and matches its recipe with the
ingredients of the household."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.assistant import assistant_ai as ai
from app.assistant import assistant_usage as usage
from app.assistant.assistant_schemas import (
    Block,
    ConversationIn,
    ImageBlock,
    Message,
    ProposedIngredient,
    RecipeBlock,
    TextBlock,
)
from app.household.household_models import HouseholdMember
from app.recipes import recipe_service as recipes
from app.recipes.recipe_models import Ingredient, IngredientKind


def _turn(message: Message, photos: dict[uuid.UUID, bytes]) -> ai.Turn:
    text = "\n\n".join(b.text for b in message.content if isinstance(b, TextBlock))
    if message.role == "assistant":
        recipe = next((b for b in message.content if isinstance(b, RecipeBlock)), None)
        draft = ai.DraftRecipe.model_validate(recipe.model_dump()) if recipe else None
        # The model sees its earlier answers in the format it wrote them
        return ai.Turn("assistant", ai.Answer(reply=text, recipe=draft).model_dump_json())
    image_ids = [b.id for b in message.content if isinstance(b, ImageBlock)]
    images = [photos[i] for i in image_ids if i in photos]
    if missing := len(image_ids) - len(images):
        text = f"[{missing} earlier photo(s), no longer available]\n\n{text}".strip()
    return ai.Turn("user", text, images)


def _quantity(value: float | None) -> float | None:
    """Rounded like in the database; null if a recipe could not hold it."""
    value = round(value or 0, 3)
    return value if 0 < value < 10_000_000 else None


def _proposal(draft: ai.DraftRecipe, ingredients: list[Ingredient]) -> RecipeBlock:
    """The recipe within the limits of `RecipeIn`, with the household's ingredients."""
    by_name = {i.name.lower(): i for i in ingredients}
    rows = []
    for item in draft.ingredients[:100]:
        name = item.name.strip()[:100]
        if not name:
            continue
        known = by_name.get(name.lower())
        rows.append(
            ProposedIngredient(
                ingredient_id=known.id if known else None,
                name=known.name if known else name,
                quantity=_quantity(item.quantity),
                unit=item.unit,
                note=(item.note or "").strip()[:200] or None,
                uncertain=item.uncertain,
            )
        )
    return RecipeBlock(
        type="recipe",
        title=draft.title.strip()[:200],
        servings=draft.servings if draft.servings and 1 <= draft.servings <= 100 else None,
        ingredients=rows,
        steps=[s.strip()[:5000] for s in draft.steps[:100] if s.strip()],
    )


def answer(
    db: Session,
    member: HouseholdMember,
    conversation: ConversationIn,
    photos: dict[uuid.UUID, bytes],
) -> Message:
    """Raises DailyLimitError, AIUnavailableError or AIAnswerError."""
    ingredients = recipes.list_ingredients(db, member.household)
    turns = [_turn(m, photos) for m in conversation.messages]

    request = usage.start_request(db, member)
    try:
        result = ai.ask(turns, [i.name for i in ingredients if i.kind is IngredientKind.FOOD])
    except ai.AIUnavailableError:
        usage.cancel_request(db, request)
        raise
    usage.finish_request(db, request, result.input_tokens, result.output_tokens)

    content: list[Block] = []
    if reply := result.answer.reply.strip():
        content.append(TextBlock(type="text", text=reply[:20_000]))
    if result.answer.recipe:
        content.append(_proposal(result.answer.recipe, ingredients))
    if not content:
        raise ai.AIAnswerError("The answer is empty")
    return Message(id=uuid.uuid4(), role="assistant", created_at=datetime.now(UTC), content=content)