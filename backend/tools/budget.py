"""One budget calculation for accepted itineraries, transport and presentation."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from backend.rag.config import CONFIG_DIR, read_yaml

BudgetStatus = Literal['confirmed_within_budget', 'likely_within_budget', 'over_budget', 'unknown']


class CostBreakdown(BaseModel):
    hotel_total: Decimal
    listed_activity_min: Decimal
    listed_activity_max: Decimal
    unpriced_count: int
    headroom_for_unpriced: Decimal
    traveler_assumption: str


def calculate_budget(itinerary, budget, *, travelers=1, assumed=True, missing_lodging=False):
    """High-end known costs are not a claim that unknown costs are zero."""
    items = [item for day in itinerary.days for item in day.items]
    compatible = all(i.currency == itinerary.trip.currency for i in items if i.cost is not None)
    known = [i for i in items if i.cost is not None and i.cost_basis != 'unknown' and i.currency == itinerary.trip.currency]
    activities = [i for i in items if i.category not in {'hotel', 'flight'}]
    unpriced = sum(i.cost is None or i.cost_basis == 'unknown' for i in activities)
    low = sum((i.cost for i in known), Decimal(0))
    high = sum((i.cost_max if i.cost_max is not None else i.cost for i in known), Decimal(0))
    amount = Decimal(str(budget))
    share = Decimal(str(read_yaml(CONFIG_DIR / 'inventory.yaml').get('budget', {}).get('max_unpriced_share', 0.5)))
    status: BudgetStatus = 'unknown'
    if compatible and low > amount:
        status = 'over_budget'
    elif compatible and not missing_lodging and items and high <= amount:
        if len(known) == len(items):
            status = 'confirmed_within_budget'
        elif activities and Decimal(unpriced)/len(activities) <= share:
            status = 'likely_within_budget'
    listed = [i for i in known if i.category not in {'hotel', 'flight'} and i.cost_basis in {'listed', 'free_listed'}]
    breakdown = CostBreakdown(
        hotel_total=sum((i.cost for i in known if i.category == 'hotel'), Decimal(0)),
        listed_activity_min=sum((i.cost for i in listed), Decimal(0)),
        listed_activity_max=sum((i.cost_max if i.cost_max is not None else i.cost for i in listed), Decimal(0)),
        unpriced_count=sum(i.cost is None or i.cost_basis == 'unknown' or i.currency != itinerary.trip.currency for i in items), headroom_for_unpriced=amount-high,
        traveler_assumption='per traveler, 1 traveler assumed' if assumed else f"per traveler, totals for {travelers} {'traveler' if travelers == 1 else 'travelers'} requested")
    return status, True if status == 'confirmed_within_budget' else False if status == 'over_budget' else None, breakdown


def apply_budget(output, budget, **kwargs):
    if output.itinerary is None or budget is None:
        output.budget_status, output.budget_met, output.cost_breakdown = 'unknown', None, None
    else:
        output.budget_status, output.budget_met, output.cost_breakdown = calculate_budget(output.itinerary, budget, **kwargs)
        if any(i['name'] in {'price_must_match_tool_result', 'missing_tool_result_id', 'currency_mismatch'} and i.get('severity') == 'error' for i in output.issues):
            output.budget_status, output.budget_met = 'unknown', None

