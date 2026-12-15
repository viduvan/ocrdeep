"""`tf()` declares a schema field together with its row in the Tradelink Excel field list."""
from typing import Any

from pydantic import Field


def tf(excel: str, *, required: bool = False, hint: str = "") -> Any:
    """excel: the sheet's 'Field name (EN)' cell, verbatim; required: its 'Bắt buộc' = Y; hint: prompt guidance."""
    return Field(default=None, description=hint or None, json_schema_extra={"excel": excel, "required": required})
