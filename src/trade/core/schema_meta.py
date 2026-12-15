"""Read the Excel metadata attached with tf() back out of a schema."""
import typing
from datetime import date
from typing import Dict, Iterator, List, Optional, Sequence, Tuple, Type

from pydantic import BaseModel
from pydantic.fields import FieldInfo


def _extra(field: FieldInfo) -> dict:
    return field.json_schema_extra if isinstance(field.json_schema_extra, dict) else {}


def list_item_model(field: FieldInfo) -> Optional[Type[BaseModel]]:
    """The item model of a List[Model] field, else None."""
    if typing.get_origin(field.annotation) in (list, List):
        args = typing.get_args(field.annotation)
        if args and isinstance(args[0], type) and issubclass(args[0], BaseModel):
            return args[0]
    return None


def scalar_kind(field: FieldInfo) -> str:
    """'date' | 'number' | 'string' for the prompt skeleton."""
    args = typing.get_args(field.annotation) or (field.annotation,)
    if date in args:
        return "date"
    if float in args or int in args:
        return "number"
    return "string"


def iter_fields(model: Type[BaseModel], prefix: str = "", all_fields: bool = False) -> Iterator[Tuple[str, FieldInfo]]:
    """(dotted path, FieldInfo) for every tf() field (every field when all_fields),
    descending into List[Model] as 'name[].child'."""
    for name, field in model.model_fields.items():
        item = list_item_model(field)
        if item is not None:
            yield from iter_fields(item, f"{prefix}{name}[].", all_fields)
        elif all_fields or "excel" in _extra(field):
            yield f"{prefix}{name}", field


def excel_names(model: Type[BaseModel]) -> Dict[str, str]:
    """Excel 'Field name (EN)' -> dotted path."""
    return {_extra(f)["excel"]: path for path, f in iter_fields(model)}


def is_required(field: FieldInfo) -> bool:
    return bool(_extra(field).get("required"))


def _empty(value) -> bool:
    return value is None or value == "" or value == []


def missing_required(obj: BaseModel, required_paths: Sequence[str] = ()) -> List[str]:
    """Paths of required fields that are empty; list items are checked per row (itemList[0].quantity).

    required_paths: extra required fields for schemas without tf() metadata ("invoiceID", "itemList[].amount").
    """
    top = {p for p in required_paths if "[]." not in p}
    nested: Dict[str, List[str]] = {}
    for p in required_paths:
        if "[]." in p:
            head, tail = p.split("[].", 1)
            nested.setdefault(head, []).append(tail)
    missing: List[str] = []
    for name, field in type(obj).model_fields.items():
        value = getattr(obj, name)
        if list_item_model(field) is not None:
            for i, row in enumerate(value or []):
                missing += [f"{name}[{i}].{p}" for p in missing_required(row, nested.get(name, ()))]
        elif (is_required(field) or name in top) and _empty(value):
            missing.append(name)
    return missing
