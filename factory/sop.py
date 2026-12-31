"""Listing conversion SOP, machine-checked. Every doubt a buyer can have must be answered in the listing before they buy.
Built on Hormozi's value equation (Offers, Chapter 6): raise Dream Outcome and Perceived Likelihood of Achievement, lower
Time Delay and Effort and Sacrifice; plus reverse the risk (Offers, Chapter 15). See docs/listing-conversion-sop.md."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Hesitation:
    id: str
    pillar: str  # dream outcome | likelihood | time delay | effort | risk
    thought: str  # what the buyer is silently asking
    any_of: tuple = ()
    all_of: tuple = ()


HESITATIONS = [
    Hesitation("dream-outcome", "dream outcome", "What will my money life look like with this?", ("left to spend",)),
    Hesitation("bonuses", "dream outcome", "Is there extra value for the price?", ("bonus",)),
    Hesitation("tested", "likelihood", "Will it actually work, or break?", ("tested",)),
    Hesitation("fits-my-pay", "likelihood", "Does it fit how I'm paid?", all_of=("every week", "every 2 weeks", "every 4 weeks", "twice a month", "once a month")),
    Hesitation("currency", "likelihood", "Does it work in my currency?", ("currency",)),
    Hesitation("excel-version", "likelihood", "Will it open in my version of Excel?", ("excel 2021",)),
    Hesitation("devices", "likelihood", "Can I use it on my phone or tablet?", all_of=("phone", "tablet")),
    Hesitation("what-included", "likelihood", "Exactly what do I get?", ("you will receive",)),
    Hesitation("setup-time", "time delay", "How long until I'm using it?", ("two minutes",)),
    Hesitation("instant", "time delay", "When do I get it?", all_of=("instant", "download")),
    Hesitation("how-it-works", "time delay", "What are the steps after I buy?", ("how it works",)),
    Hesitation("editable", "effort", "Can I change it?", ("editable",)),
    Hesitation("no-formulas", "effort", "Do I have to build formulas or know Excel?", ("no formulas",)),
    Hesitation("nothing-to-install", "effort", "Do I have to install anything?", ("nothing to install",)),
    Hesitation("google-account", "effort", "Do I need a Google account?", ("google account",)),
    Hesitation("language", "effort", "What language is it in?", ("english",)),
    Hesitation("no-subscription", "effort", "Is there a monthly fee?", ("no subscription",)),
    Hesitation("privacy", "risk", "Does the seller see my numbers?", ("never see",)),
    Hesitation("support", "risk", "What if I get lost?", ("we'll help",)),
    Hesitation("make-it-right", "risk", "What if it doesn't work for me?", ("make it right",)),
    Hesitation("returns-honest", "risk", "Can I return it?", ("returns aren't accepted",)),
    Hesitation("personal-use", "risk", "What am I allowed to do with it?", ("personal use",)),
    Hesitation("not-advice", "risk", "Is this financial advice?", ("not financial advice",)),
]


def audit(text: str) -> list[str]:
    """Ids of the buyer doubts the text does not answer. Empty list = nothing left to hesitate over."""
    t = text.lower()
    return [h.id for h in HESITATIONS
            if not (any(k in t for k in h.any_of) if h.any_of else True) or not all(k in t for k in h.all_of)]
