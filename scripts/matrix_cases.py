"""The setups every live checker runs (Google Sheets, real Excel): each product defines its own `cases()`."""
from factory.products import pick

P = pick()
CASES = P.cases()
