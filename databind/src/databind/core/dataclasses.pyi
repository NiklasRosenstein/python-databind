# Dataclass and field overloads adapted from typeshed @04f0113.
from dataclasses import (
    KW_ONLY as KW_ONLY,
    MISSING as MISSING,
    Field as Field,
    FrozenInstanceError as FrozenInstanceError,
    InitVar as InitVar,
    asdict as asdict,
    astuple as astuple,
    fields as fields,
    is_dataclass as is_dataclass,
    make_dataclass as make_dataclass,
    replace as replace,
)
from typing import Any, Callable, Mapping, TypeVar, overload

_T = TypeVar("_T")
ANNOTATIONS_METADATA_KEY: str

@overload
def dataclass(__cls: type[_T]) -> type[_T]: ...
@overload
def dataclass(__cls: None) -> Callable[[type[_T]], type[_T]]: ...
@overload
def dataclass(
    *,
    init: bool = ...,
    repr: bool = ...,
    eq: bool = ...,
    order: bool = ...,
    unsafe_hash: bool = ...,
    frozen: bool = ...,
    match_args: bool = ...,
    kw_only: bool = ...,
    slots: bool = ...,
    weakref_slot: bool = ...,
) -> Callable[[type[_T]], type[_T]]: ...
@overload  # `default` and `default_factory` are optional and mutually exclusive.
def field(
    *,
    default: _T,
    init: bool = ...,
    repr: bool = ...,
    hash: bool | None = ...,
    compare: bool = ...,
    metadata: Mapping[str, Any] | None = ...,
    kw_only: bool = ...,
    annotations: list[Any] | None = ...,
) -> _T: ...
@overload
def field(
    *,
    default_factory: Callable[[], _T],
    init: bool = ...,
    repr: bool = ...,
    hash: bool | None = ...,
    compare: bool = ...,
    metadata: Mapping[str, Any] | None = ...,
    kw_only: bool = ...,
    annotations: list[Any] | None = ...,
) -> _T: ...
@overload
def field(
    *,
    init: bool = ...,
    repr: bool = ...,
    hash: bool | None = ...,
    compare: bool = ...,
    metadata: Mapping[str, Any] | None = ...,
    kw_only: bool = ...,
    annotations: list[Any] | None = ...,
) -> Any: ...
