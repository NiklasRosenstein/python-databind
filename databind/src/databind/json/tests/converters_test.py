import dataclasses
import datetime
import decimal
import enum
import typing as t
import uuid
from collections import namedtuple

import pytest
from nr.date import duration

from databind.core.context import Context, Direction
from databind.core.converter import ConversionError, Converter, NoMatchingConverter
from databind.core.mapper import ObjectMapper
from databind.core.settings import (  # noqa: F401
    Alias,
    DeserializeAs,
    ExtraKeys,
    Flattened,
    Remainder,
    SerializeDefaults,
    Strict,
    Union,
)
from databind.json.converters import (
    AnyConverter,
    CollectionConverter,
    DatetimeConverter,
    DecimalConverter,
    EnumConverter,
    LiteralConverter,
    MappingConverter,
    OptionalConverter,
    PlainDatatypeConverter,
    SchemaConverter,
    StringifyConverter,
    UnionConverter,
)
from databind.json.module import JsonConverterSupport, JsonModule
from databind.json.settings import JsonConverter


def make_mapper(converters: t.List[Converter]) -> ObjectMapper[t.Any, t.Any]:
    mapper = ObjectMapper[t.Any, t.Any]()
    for converter in converters:
        mapper.module.register(converter)
    return mapper


def test_any_converter() -> None:
    mapper = make_mapper([AnyConverter()])
    assert mapper.convert(Direction.SERIALIZE, "foobar", t.Any) == "foobar"
    assert mapper.convert(Direction.SERIALIZE, 42, t.Any) == 42
    assert mapper.convert(Direction.SERIALIZE, t.Any, t.Any) == t.Any


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_plain_datatype_converter(direction: Direction) -> None:
    mapper = make_mapper([PlainDatatypeConverter()])

    # test strict

    assert mapper.convert(direction, "foobar", str) == "foobar"
    assert mapper.convert(direction, 42, int) == 42
    assert mapper.convert(direction, 42.0, int) == 42
    with pytest.raises(ConversionError):
        mapper.convert(direction, 42.5, int)
    with pytest.raises(ConversionError):
        assert mapper.convert(direction, "42", int)

    # test non-strict

    mapper.settings.add_global(Strict(False))
    if direction == Direction.SERIALIZE:
        with pytest.raises(ConversionError):
            assert mapper.convert(direction, "42", int)

    else:
        assert mapper.convert(direction, "42", int) == 42
        with pytest.raises(ConversionError):
            mapper.convert(direction, "foobar", int)

    # None should behave the same in both cases
    assert mapper.convert(direction, None, type(None)) is None
    assert mapper.convert(direction, None, None) is None


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_decimal_converter(direction: Direction) -> None:
    mapper = make_mapper([DecimalConverter()])

    pi = decimal.Decimal("3.141592653589793")
    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, pi, decimal.Decimal) == str(pi)

    else:
        assert mapper.convert(direction, str(pi), decimal.Decimal) == pi
        with pytest.raises(ConversionError):
            assert mapper.convert(direction, 3.14, decimal.Decimal)
        assert mapper.convert(direction, 3.14, decimal.Decimal, settings=[Strict(False)]) == decimal.Decimal(3.14)


@pytest.mark.parametrize("direction", (Direction.DESERIALIZE, Direction.SERIALIZE))
# @pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_enum_converter(direction: Direction) -> None:
    mapper = make_mapper([EnumConverter()])

    class Pet(enum.Enum):
        CAT = enum.auto()
        DOG = enum.auto()
        LION: t.Annotated[int, Alias("KITTY")] = enum.auto()  # type: ignore[misc,assignment]

    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, Pet.CAT, Pet) == "CAT"
        assert mapper.convert(direction, Pet.DOG, Pet) == "DOG"
        assert mapper.convert(direction, Pet.LION, Pet) == "KITTY"
    else:
        assert mapper.convert(direction, "CAT", Pet) == Pet.CAT
        assert mapper.convert(direction, "DOG", Pet) == Pet.DOG
        assert mapper.convert(direction, "KITTY", Pet) == Pet.LION

    class Flags(enum.IntEnum):
        A = 1
        B = 2

    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, Flags.A, Flags) == 1
        assert mapper.convert(direction, Flags.B, Flags) == 2
        with pytest.raises(ConversionError):
            assert mapper.convert(direction, Flags.A | Flags.B, Flags)
    else:
        assert mapper.convert(direction, 1, Flags) == Flags.A
        assert mapper.convert(direction, 2, Flags) == Flags.B
        with pytest.raises(ConversionError):
            assert mapper.convert(direction, 3, Flags)


def test_optional_converter() -> None:
    mapper = make_mapper([OptionalConverter(), PlainDatatypeConverter()])
    assert mapper.convert(Direction.SERIALIZE, 42, t.Optional[int]) == 42
    assert mapper.convert(Direction.SERIALIZE, None, t.Optional[int]) is None
    assert mapper.convert(Direction.SERIALIZE, 42, int) == 42
    with pytest.raises(ConversionError):
        assert mapper.convert(Direction.SERIALIZE, None, int)


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_datetime_converter(direction: Direction) -> None:
    mapper = make_mapper([DatetimeConverter()])

    tests = [
        (datetime.time(11, 30, 10), "11:30:10.0"),
        (datetime.date(2022, 2, 4), "2022-02-04"),
        (datetime.datetime(2022, 2, 4, 11, 30, 10), "2022-02-04T11:30:10.0"),
    ]

    for py_value, str_value in tests:
        if direction == Direction.SERIALIZE:
            assert mapper.convert(direction, py_value, type(py_value)) == str_value
        else:
            assert mapper.convert(direction, str_value, type(py_value)) == py_value


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_duration_converter(direction: Direction) -> None:
    mapper = make_mapper([StringifyConverter(duration, duration.parse), SchemaConverter(), PlainDatatypeConverter()])

    # Test parsing duration from strings.

    test_from_strings = [
        (duration(2, 1, 4, 0, 3), "P2Y1M4WT3H"),
        (duration(seconds=10), "PT10S"),
        (duration(days=1, minutes=5), "P1DT5M"),
    ]

    for py_value, str_value in test_from_strings:
        if direction == Direction.SERIALIZE:
            assert mapper.convert(direction, py_value, duration) == str_value
        else:
            assert mapper.convert(direction, str_value, duration) == py_value

    # Test parsing duration from objects (it is also a dataclass).

    test_from_dicts = [
        (duration(2, 1, 4, 0, 3), {"years": 2, "months": 1, "weeks": 4, "hours": 3}),
        (duration(seconds=10), {"seconds": 10}),
        (duration(days=1, minutes=5), {"days": 1, "minutes": 5}),
    ]

    for py_value, obj_value in test_from_dicts:
        if direction == Direction.SERIALIZE:
            assert mapper.convert(direction, py_value, duration) == str(py_value)  # obj_value
        else:
            assert mapper.convert(direction, obj_value, duration) == py_value


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_stringify_converter(direction: Direction) -> None:
    mapper = make_mapper([StringifyConverter(uuid.UUID)])

    uid = uuid.uuid4()
    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, uid, uuid.UUID) == str(uid)
    else:
        assert mapper.convert(direction, str(uid), uuid.UUID) == uid


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_mapping_converter(direction: Direction) -> None:
    mapper = make_mapper([AnyConverter(), MappingConverter(), PlainDatatypeConverter()])

    with pytest.raises(ConversionError) as excinfo:
        mapper.convert(direction, {"a": 1}, t.Mapping)
    assert str(excinfo.value).splitlines()[0] == "could not find key/value type in TypeHint(typing.Mapping)"

    assert mapper.convert(direction, {"a": 1}, t.Mapping[str, int]) == {"a": 1}
    assert mapper.convert(direction, {"a": 1}, t.MutableMapping[str, int]) == {"a": 1}
    assert mapper.convert(direction, {"a": 1}, t.Dict[str, int]) == {"a": 1}
    with pytest.raises(ConversionError):
        assert mapper.convert(direction, 1, t.Mapping[int, str])

    K = t.TypeVar("K")
    V = t.TypeVar("V")

    class CustomDict(t.Dict[K, V]):
        pass

    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, CustomDict({"a": 1}), CustomDict[str, int]) == {"a": 1}
    else:
        assert mapper.convert(direction, {"a": 1}, CustomDict[str, int]) == CustomDict({"a": 1})

    # class FixedDict(t.Dict[int, str]):
    #   pass
    # if direction == Direction.SERIALIZE:
    #   assert mapper.convert(direction, FixedDict({"a": 1}), FixedDict) == {"a": 1}
    # else:
    #   assert mapper.convert(direction, {"a": 1}, FixedDict) == FixedDict({"a": 1})


def test__MappingConverter__cannot_deserialize_dict_without_key_value_annotations() -> None:
    mapper = make_mapper([MappingConverter()])
    with pytest.raises(ConversionError) as excinfo:
        mapper.deserialize({"a": 1, "b": 2}, dict)
    assert str(excinfo.value).splitlines()[0] == "could not find key/value type in TypeHint(dict)"
    with pytest.raises(ConversionError) as excinfo:
        mapper.deserialize({"a": 1, "b": 2}, t.Dict)
    assert str(excinfo.value).splitlines()[0] == "could not find key/value type in TypeHint(typing.Dict)"


def test__MappingConverter__can_deserialize_dict_with_key_value_annotations() -> None:
    mapper = make_mapper([PlainDatatypeConverter(), MappingConverter()])
    assert mapper.deserialize({"a": 1, "b": 2}, dict[str, int]) == {"a": 1, "b": 2}
    assert mapper.deserialize({"a": 1, "b": 2}, t.Dict[str, int]) == {"a": 1, "b": 2}


def test__MappingConverter__can_serde_custom_key_type() -> None:
    @JsonConverter.using_classmethods(str, serialize="__str__", deserialize="of")
    @dataclasses.dataclass(frozen=True)
    class MyKeyType:
        a: str
        b: str

        def __str__(self) -> str:
            return f"{self.a}/{self.b}"

        @staticmethod
        def of(v: str) -> "MyKeyType":
            return MyKeyType(*v.split("/"))

    json = {"a/b": 1, "b/c": 2}
    python = {MyKeyType("a", "b"): 1, MyKeyType("b", "c"): 2}

    for key, mapper in {
        "Subset": make_mapper([PlainDatatypeConverter(), MappingConverter(), JsonConverterSupport()]),
        "JsonModule": make_mapper([JsonModule()]),
    }.items():
        print(">", key)
        assert mapper.deserialize(json, t.Mapping[MyKeyType, int]) == python
        assert mapper.serialize(python, t.Mapping[MyKeyType, int]) == json


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_collection_converter(direction: Direction) -> None:
    mapper = make_mapper([AnyConverter(), CollectionConverter(), PlainDatatypeConverter()])

    with pytest.raises(ConversionError) as excinfo:
        mapper.convert(direction, [1, 2, 3], t.Collection)
    assert str(excinfo.value).splitlines()[0] == "could not find item type in TypeHint(typing.Collection)"

    assert mapper.convert(direction, [1, 2, 3], t.Collection[int]) == [1, 2, 3]
    assert mapper.convert(direction, [1, 2, 3], t.MutableSequence[int]) == [1, 2, 3]
    assert mapper.convert(direction, [1, 2, 3], t.List[int]) == [1, 2, 3]
    with pytest.raises(ConversionError):
        mapper.convert(direction, 1, t.List[int])

    T = t.TypeVar("T")

    class CustomList(t.List[T]):
        pass

    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, CustomList([1, 2, 3]), CustomList[int]) == [1, 2, 3]
    else:
        assert mapper.convert(direction, [1, 2, 3], CustomList[int]) == CustomList([1, 2, 3])

    # class FixedList(t.List[int]):
    #   pass
    # if direction == Direction.SERIALIZE:
    #   assert mapper.convert(direction, FixedList([1, 2, 3]), FixedList) == [1, 2, 3]
    # else:
    #   assert mapper.convert(direction, [1, 2, 3], FixedList) == FixedList([1, 2, 3])


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_union_converter_nested(direction: Direction) -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter()])

    hint = t.Annotated[t.Union[int, str], Union({"int": int, "str": str})]
    if direction == Direction.DESERIALIZE:
        assert mapper.convert(direction, {"type": "int", "int": 42}, hint) == 42
    else:
        assert mapper.convert(direction, 42, hint) == {"type": "int", "int": 42}


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_union_converter_best_match(direction: Direction) -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter()])

    if direction == Direction.DESERIALIZE:
        assert mapper.convert(direction, 42, t.Union[int, str]) == 42
    else:
        assert mapper.convert(direction, 42, t.Union[int, str]) == 42


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
@pytest.mark.parametrize("value", (42, 42.5, True))
def test_union_converter_best_match_after_collection(direction: Direction, value: t.Any) -> None:
    mapper = make_mapper([JsonModule()])
    hint = t.Union[t.List[int], int, float, bool]

    result = mapper.convert(direction, value, hint)
    assert result == value
    assert type(result) is type(value)


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_union_converter_best_match_literal(direction: Direction) -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter(), LiteralConverter()])

    LiteralUnionType = t.Union[int, t.Literal["hi"], t.Literal["bye"]]

    assert mapper.convert(direction, 42, LiteralUnionType) == 42
    assert mapper.convert(direction, "hi", LiteralUnionType) == "hi"
    assert mapper.convert(direction, "bye", LiteralUnionType) == "bye"


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_union_converter_keyed(direction: Direction) -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter()])

    th = t.Annotated[t.Union[int, str], Union({"int": int, "str": str}, style=Union.KEYED)]
    if direction == Direction.DESERIALIZE:
        assert mapper.convert(direction, {"int": 42}, th) == 42
    else:
        assert mapper.convert(direction, 42, th) == {"int": 42}


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_union_converter_keyed_literal(direction: Direction) -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter(), LiteralConverter()])

    th = t.Annotated[
        t.Union[int, t.Literal["hi"], t.Literal["bye"]],
        Union({"int": int, "HiType": t.Literal["hi"], "ByeType": t.Literal["bye"]}, style=Union.KEYED),
    ]
    if direction == Direction.DESERIALIZE:
        assert mapper.convert(direction, {"int": 42}, th) == 42
        assert mapper.convert(direction, {"HiType": "hi"}, th) == "hi"
        assert mapper.convert(direction, {"ByeType": "bye"}, th) == "bye"

        with pytest.raises(ConversionError):
            mapper.convert(direction, {"ByeType": "hi"}, th)
    else:
        assert mapper.convert(direction, 42, th) == {"int": 42}
        assert mapper.convert(direction, "hi", th) == {"HiType": "hi"}
        assert mapper.convert(direction, "bye", th) == {"ByeType": "bye"}

        with pytest.raises(ConversionError):
            mapper.convert(direction, {"ByeType": "hi"}, th)


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_union_converter_flat_plain_types_not_supported(direction: Direction) -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter()])

    th = t.Annotated[t.Union[int, str], Union({"int": int, "str": str}, style=Union.FLAT)]
    if direction == Direction.DESERIALIZE:
        with pytest.raises(ConversionError) as excinfo:
            assert mapper.convert(direction, {"type": "int", "int": 42}, th)
        assert "expected int, got dict instead" in str(excinfo.value)
    else:
        with pytest.raises(ConversionError) as excinfo:
            assert mapper.convert(direction, 42, th)
        assert "The Union.FLAT style is not supported for plain member types" in str(excinfo.value)


# TODO(NiklasRosenstein): Bring back dataclass definitions in function bodies.

# @pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
# def test_schema_converter(direction: Direction):
#     mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter()])

#     class Dict1(t.TypedDict):
#         a: t.Annotated[int, Alias("afoo", "abar")] = 42
#         b: str

#     @dataclasses.dataclass
#     @typeapi.scoped  # Need this because we're defining the class with a forward reference in a function
#     class Class2:
#         a: t.Annotated["Dict1", Flattened()]  # The field "a" can be shadowed by a field of its own members
#         c: int

#     class Dict3(t.TypedDict):
#         d: t.Annotated[Class2, Flattened()]

#     @dataclasses.dataclass
#     class Class4:
#         f: t.Annotated[Dict3, Flattened()]

#     obj = Class4(Dict3(d=Class2(Dict1(a=42, b="Universe"), c=99)))
#     serialized = {"afoo": 42, "b": "Universe", "c": 99}

#     if direction == Direction.SERIALIZE:
#         assert mapper.convert(direction, obj, Class4) == serialized

#         # Test with serializing defaults disabled.
#         assert mapper.convert(direction, obj, Class4, settings=[SerializeDefaults(False)]) == {"b": "Universe", "c": 99}  # noqa: E501

#     elif direction == Direction.DESERIALIZE:
#         assert mapper.convert(direction, serialized, Class4) == obj

#         # Test an extra key.
#         serialized = {"abar": 42, "b": "Universe", "c": 99, "d": 42}
#         with pytest.raises(ConversionError) as excinfo:
#             mapper.convert(direction, serialized, Class4)
#         assert str(excinfo.value).splitlines()[0] == "encountered extra keys: {'d'}"

#         # Test with extra key, but allowed.
#         mapper.convert(direction, serialized, Class4, settings=[ExtraKeys()])

#         # Test a missing key.
#         serialized = {"a": 42, "b": "Universe"}
#         with pytest.raises(ConversionError) as excinfo:
#             mapper.convert(direction, serialized, Class4)
#         assert str(excinfo.value).splitlines()[0] == "missing required field: 'c'"


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_schema_converter_with_dict_member(direction: Direction) -> None:
    mapper = make_mapper([SchemaConverter(), MappingConverter(), PlainDatatypeConverter()])

    @dataclasses.dataclass
    class A:
        a: int
        b: t.Dict[str, int]

    if direction == Direction.SERIALIZE:
        assert mapper.convert(direction, A(1, {"spam": 2}), A) == {"a": 1, "b": {"spam": 2}}
    else:
        assert mapper.convert(direction, {"a": 1, "b": {"spam": 2}}, A) == A(1, {"spam": 2})


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_schema_converter_remainder_field(direction: Direction) -> None:
    mapper = make_mapper([SchemaConverter(), MappingConverter(), PlainDatatypeConverter()])

    @dataclasses.dataclass
    class A:
        a: int
        b: t.Annotated[t.Dict[str, int], Remainder()]

    if direction == Direction.SERIALIZE:
        assert mapper.serialize(A(1, {"spam": 2}), A) == {"a": 1, "spam": 2}
    else:
        assert mapper.deserialize({"a": 1, "spam": 2}, A) == A(1, {"spam": 2})


def test_deserialize_as() -> None:
    mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter()])

    @dataclasses.dataclass
    class A:
        a: int

    @dataclasses.dataclass
    class B(A):
        a: int = 42

    @dataclasses.dataclass
    class MyClass:
        a: t.Annotated[A, DeserializeAs(B)]

    with pytest.raises(ConversionError) as excinfo:
        assert mapper.serialize(MyClass(A(1)), MyClass) == {"a": {"a": 1}}
    assert (
        str(excinfo.value)
        == f"""expected converters_test.test_deserialize_as.<locals>.B, got converters_test.test_deserialize_as.\
<locals>.A instead

Trace:
    $: TypeHint(converters_test.test_deserialize_as.<locals>.MyClass)
    .a: TypeHint({t.Annotated[A, DeserializeAs(B)]})"""
    )

    assert mapper.serialize(MyClass(B(2)), MyClass) == {"a": {"a": 2}}
    assert mapper.deserialize({"a": {"a": 1}}, MyClass) == MyClass(B(1))
    assert mapper.deserialize({"a": {"a": 2}}, MyClass) == MyClass(B(2))
    assert mapper.deserialize({"a": {}}, MyClass) == MyClass(B(42))


def test_deserialize_union_dataclass_subclass() -> None:
    """Tests that a subclass of a dataclass marked as a union is deserialized as a dataclass."""

    @dataclasses.dataclass
    @Union(style=Union.FLAT)
    class A:
        id: int

    @Union.register(A)
    @dataclasses.dataclass
    class B(A):
        name: str

    from databind.json import load

    assert load({"type": "B", "id": 0, "name": "spam"}, A) == B(0, "spam")
    assert load({"id": 0, "name": "spam"}, B) == B(0, "spam")


def test_deserialize_and_serialize_literal_union() -> None:
    from databind.json import dump, load

    @dataclasses.dataclass
    class AwsMachine:
        region: str
        name: str
        instance_id: str
        provider: t.Literal["aws"] = "aws"

    @dataclasses.dataclass
    class AzureMachine:
        resource_group: str
        name: str
        provider: t.Literal["azure"] = "azure"

    Machine = t.Union[AwsMachine, AzureMachine]

    aws_payload = {"provider": "aws", "region": "eu-central-1", "name": "bar", "instance_id": "42"}
    aws_machine = AwsMachine("eu-central-1", "bar", "42")
    assert load(aws_payload, Machine) == aws_machine
    assert dump(aws_machine, Machine) == aws_payload
    assert dump(aws_machine, AwsMachine) == aws_payload

    azure_payload = {"provider": "azure", "resource_group": "foo", "name": "bar"}
    azure_machine = AzureMachine("foo", "bar")
    assert load(azure_payload, Machine) == azure_machine
    assert dump(azure_machine, Machine) == azure_payload
    assert dump(azure_machine, AzureMachine) == azure_payload


def test_json_converter_setting() -> None:
    from databind.json import dump, load

    class MyConverter(Converter):
        def __init__(self, return_value: t.Any, skip: bool = False) -> None:
            self.return_value = return_value
            self.skip = skip
            super().__init__()

        def convert(self, ctx: Context) -> t.Any:
            if self.skip:
                raise NotImplementedError
            return self.return_value

    @JsonConverter(MyConverter("Oh HELLO"))
    @dataclasses.dataclass
    class MyClass1:
        a: int

    assert load({"a": 42}, MyClass1) == "Oh HELLO"  # type: ignore[comparison-overlap]  # Non-overlapping equality check  # noqa: E501
    assert load({}, MyClass1) == "Oh HELLO"  # type: ignore[comparison-overlap]  # Non-overlapping equality check  # noqa: E501
    assert load({}, t.Annotated[MyClass1, JsonConverter(MyConverter("I am better"))]) == "I am better"

    class AnotherClass:
        pass

    with pytest.raises(NoMatchingConverter):
        assert dump(None, AnotherClass)

    assert dump(None, t.Annotated[AnotherClass, JsonConverter(MyConverter(42))]) == 42

    @dataclasses.dataclass
    class MyClass2:
        a: int

    assert load({"a": 42}, MyClass1) == "Oh HELLO"  # type: ignore[comparison-overlap]  # Non-overlapping equality check  # noqa: E501
    assert load({"a": 42}, MyClass2) == MyClass2(42)
    assert load({"a": 42}, t.Annotated[MyClass2, JsonConverter(MyConverter("foo"))]) == "foo"
    assert load({"a": 42}, t.Annotated[MyClass2, JsonConverter(MyConverter(None, skip=True))]) == MyClass2(42)


def test_deserialize_tuple() -> None:
    import databind.json

    assert databind.json.load([1, 2], t.Tuple[int, int]) == (1, 2)
    assert databind.json.load([1, "foo"], t.Tuple[int, str]) == (1, "foo")
    assert databind.json.load([1, 2, 3], t.Tuple[int, ...]) == (1, 2, 3)
    assert databind.json.load([], t.Tuple[int, ...]) == ()

    with pytest.raises(ConversionError) as excinfo:
        databind.json.load([1, 42], t.Tuple[int, str])
    assert excinfo.value.message == "expected str, got int instead"

    with pytest.raises(ConversionError) as excinfo:
        databind.json.load([1, 42, 3], t.Tuple[int, int])
    assert excinfo.value.message == "expected a tuple of length 2, found 3"


def test__namedtuple__cannot_serde() -> None:
    """
    There is no type information for #collections.namedtuples.
    """

    mapper = make_mapper([CollectionConverter(), PlainDatatypeConverter(), AnyConverter()])

    nt = namedtuple("nt", ["a", "b"])

    with pytest.raises(ConversionError) as excinfo:
        print(mapper.serialize(nt(1, 2), nt))
    assert str(excinfo.value).splitlines()[0] == "could not find item type in TypeHint(converters_test.nt)"
    with pytest.raises(ConversionError) as excinfo:
        print(mapper.deserialize([1, 2], nt))
    assert str(excinfo.value).splitlines()[0] == "could not find item type in TypeHint(converters_test.nt)"


def test__typing_NamedTuple() -> None:
    mapper = make_mapper([CollectionConverter(), PlainDatatypeConverter()])

    class Nt(t.NamedTuple):
        a: int
        b: "str"

    assert mapper.serialize(Nt(1, "2"), Nt) == {"a": 1, "b": "2"}
    assert mapper.deserialize({"a": 1, "b": "2"}, Nt) == Nt(1, "2")


T_Page = t.TypeVar("T_Page", bound="Page[t.Any]")


@dataclasses.dataclass
class Page(t.Generic[T_Page]):
    name: str
    children: t.List[T_Page]


@dataclasses.dataclass
class SpecificPage(Page["SpecificPage"]):
    pass


def test__parameterized_base_type_with_forward_ref() -> None:
    mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter(), CollectionConverter()])
    payload = {"name": "root", "children": [{"name": "child", "children": []}]}
    expected = SpecificPage("root", [SpecificPage("child", [])])
    assert mapper.deserialize(payload, SpecificPage) == expected
    mapper.serialize(expected, SpecificPage) == payload


def test__parameterized_self_referential_generic_cannot_be_processed() -> None:
    """
    A self-referential generic type (or nested generic type) cannot be properly parameterized in Mypy. [1]

    For the page type above, if you would like to use it as-is, you would need to infinitely parameterized it,
    as in `Page[Page[Page[Page[Page[... etc]]]]]`. As far as I am aware (@NiklasRosenstein, 2023.06.10), this can
    only be solved by creating a dedicated specialized type that is self-referential via its base-class:

    ```py
    class MyPage(Page["MyPage"]):
        pass
    ```

    When we encounter a partially parameterized type like `Page[Page]` (the inner `Page` is missing a type parameter),
    databind will not have a way of knowing the value for the type parameter of the inner `Page` and will therefore
    fail with an error like this:

    ```
    databind.core.converter.NoMatchingConverter: no deserializer for `TypeHint(~T_Page)` and payload of type `dict`
    ```

    [1]: https://github.com/python/mypy/issues/13693
    """

    mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter(), CollectionConverter()])

    payload = {
        "name": "root",
        "children": [
            {
                "name": "child",
                "children": [
                    # This is the level at which the deserialization will fail.
                    {"name": "grandchild", "children": []}
                ],
            }
        ],
    }

    with pytest.raises(NoMatchingConverter) as excinfo:
        mapper.deserialize(payload, Page[Page])  # type: ignore[type-arg]
    assert str(excinfo.value).splitlines()[0] == "no deserializer for `TypeHint(~T_Page)` and payload of type `dict`"

    # It works with an additional level of page parameterization.
    assert mapper.deserialize(payload, Page[Page[Page[Page]]]) == Page(  # type: ignore[type-arg]
        "root", [Page("child", [Page("grandchild", [])])]
    )


def test__list__fails_without_type_parameter() -> None:
    mapper = make_mapper([AnyConverter(), CollectionConverter()])
    with pytest.raises(ConversionError) as excinfo:
        mapper.deserialize([1, 2, 3], list)
    assert str(excinfo.value).splitlines()[0] == "could not find item type in TypeHint(list)"
    with pytest.raises(ConversionError) as excinfo:
        mapper.deserialize([1, 2, 3], t.List)
    assert str(excinfo.value).splitlines()[0] == "could not find item type in TypeHint(typing.List)"


def test__list__subclass_items_deserialized_correctly() -> None:
    class MyList(t.List[SpecificPage]):
        pass

    mapper = make_mapper([SchemaConverter(), AnyConverter(), CollectionConverter(), PlainDatatypeConverter()])
    assert mapper.deserialize([{"name": "foo", "children": []}], t.List[SpecificPage]) == MyList(
        [SpecificPage("foo", [])]
    )
    assert mapper.deserialize([{"name": "foo", "children": []}], MyList) == MyList([SpecificPage("foo", [])])


def test__JsonConverter__using_classmethods_on_plain_class() -> None:
    @JsonConverter.using_classmethods(str, serialize="__str__", deserialize="of")
    class MyCls:
        def __eq__(self, other: t.Any) -> bool:
            return type(other) is MyCls

        def __str__(self) -> str:
            return "MyCls"

        @classmethod
        def of(cls, v: str) -> "MyCls":
            assert v == "MyCls"
            return cls()

    mapper = make_mapper([JsonConverterSupport()])
    assert mapper.serialize(MyCls(), MyCls) == "MyCls"
    assert mapper.deserialize("MyCls", MyCls) == MyCls()


UnboundTypeVar = t.TypeVar("UnboundTypeVar")


@dataclasses.dataclass
class GenericClass(t.Generic[UnboundTypeVar]):
    a_field: int


@dataclasses.dataclass
class InheritGeneric(GenericClass):  # type: ignore[type-arg]
    b_field: str


@pytest.mark.parametrize("direction", (Direction.SERIALIZE, Direction.DESERIALIZE))
def test_convert_generic_dataclass(direction: Direction) -> None:
    """Regression test for #66: dataclasses inheriting from Generic with an uninstantiated TypeVar don't get their
    parents' fields.
    """
    mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter()])

    if direction == Direction.SERIALIZE:
        obj = InheritGeneric(2, "hi")
        assert mapper.convert(direction, obj, InheritGeneric) == {"a_field": obj.a_field, "b_field": obj.b_field}
    else:
        obj = InheritGeneric(4, "something")
        assert mapper.convert(direction, {"a_field": obj.a_field, "b_field": obj.b_field}, InheritGeneric) == obj


def test_extra_keys_on_subclass_creates_own_settings() -> None:
    """Regression test: ExtraKeys() applied to a subclass must create its own __databind_settings__,
    not append to the parent's list via MRO traversal."""
    from databind.core.settings import get_class_settings

    @ExtraKeys()
    @dataclasses.dataclass
    class Parent:
        a: int

    @ExtraKeys()
    @dataclasses.dataclass
    class Child(Parent):
        b: str = ""

    # Each class must have its own independent __databind_settings__ list.
    assert "__databind_settings__" in vars(Parent)
    assert "__databind_settings__" in vars(Child)
    assert vars(Parent)["__databind_settings__"] is not vars(Child)["__databind_settings__"]

    # get_class_settings must find ExtraKeys on each class independently.
    assert list(get_class_settings(Parent, ExtraKeys)) != []
    assert list(get_class_settings(Child, ExtraKeys)) != []

    # Parent's settings list must not be polluted with Child's decorator.
    assert len(vars(Parent)["__databind_settings__"]) == 1


def test_extra_keys_subclass_deserialization_allows_extra_keys() -> None:
    """Regression test: ExtraKeys() on a subclass must allow extra keys during deserialization."""
    mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter()])

    @ExtraKeys()
    @dataclasses.dataclass
    class Parent:
        a: int

    @ExtraKeys()
    @dataclasses.dataclass
    class Child(Parent):
        b: str = ""

    # Child should allow extra keys because it is decorated with ExtraKeys().
    result = mapper.deserialize({"a": 1, "b": "hello", "extra": "ignored"}, Child)
    assert result == Child(a=1, b="hello")


def test_extra_keys_parent_decorated_child_inherits_and_can_override() -> None:
    """When only the parent has ExtraKeys(), the child inherits that permission via MRO traversal.
    The child can override it by decorating with @ExtraKeys(allow=False)."""
    mapper = make_mapper([SchemaConverter(), PlainDatatypeConverter()])

    @ExtraKeys()
    @dataclasses.dataclass
    class Parent:
        a: int

    @dataclasses.dataclass
    class ChildInheriting(Parent):
        b: str = ""

    @ExtraKeys(allow=False)
    @dataclasses.dataclass
    class ChildOverriding(Parent):
        b: str = ""

    # Child inherits ExtraKeys() from parent, so extra keys are allowed.
    result = mapper.deserialize({"a": 1, "b": "hello", "extra": "ignored"}, ChildInheriting)
    assert result == ChildInheriting(a=1, b="hello")

    # Child explicitly overrides with ExtraKeys(allow=False), so extra keys raise an error.
    with pytest.raises(ConversionError) as excinfo:
        mapper.deserialize({"a": 1, "b": "hello", "extra": "ignored"}, ChildOverriding)
    assert "extra" in str(excinfo.value)


def test_union_literal() -> None:
    mapper = make_mapper([UnionConverter(), PlainDatatypeConverter(), LiteralConverter()])

    IntType = t.Union[int, t.Literal["hi", "bye"]]
    StrType = t.Union[str, t.Literal["hi", "bye"]]

    assert mapper.serialize("hi", IntType) == "hi"
    assert mapper.serialize(2, IntType) == 2

    assert mapper.serialize("bye", StrType) == "bye"
    assert mapper.serialize("other", StrType) == "other"

    assert mapper.deserialize("hi", IntType) == "hi"
    assert mapper.deserialize(2, IntType) == 2

    assert mapper.deserialize("bye", StrType) == "bye"
    assert mapper.deserialize("other", StrType) == "other"


def test_union_not_inherited_by_subclass() -> None:
    """Regression test for #80: Union settings on a base class must not be inherited by subclasses
    via MRO traversal, as this causes infinite recursion during serialization/deserialization."""

    @Union(style=Union.FLAT)
    @dataclasses.dataclass
    class Base:
        x: float = 0.0

    @Union.register(Base, "a")
    @dataclasses.dataclass
    class A(Base):
        pass

    @Union.register(Base, "b")
    @dataclasses.dataclass
    class B(Base):
        y: float = 0.0

    mapper = make_mapper([CollectionConverter(), UnionConverter(), SchemaConverter(), PlainDatatypeConverter()])

    # Deserialize via union base type
    result = mapper.deserialize({"type": "a", "x": 1.0}, Base)
    assert result == A(x=1.0)

    # Serialize via union base type
    result = mapper.serialize(A(x=1.0), Base)
    assert result == {"type": "a", "x": 1.0}

    # Deserialize list of union base type
    result = mapper.deserialize([{"type": "a", "x": 1.0}, {"type": "b", "x": 2.0, "y": 3.0}], t.List[Base])
    assert result == [A(x=1.0), B(x=2.0, y=3.0)]

    # Serialize list of union base type
    result = mapper.serialize([A(x=1.0), B(x=2.0, y=3.0)], t.List[Base])
    assert result == [{"type": "a", "x": 1.0}, {"type": "b", "x": 2.0, "y": 3.0}]

    # Direct deserialization of a union member as its own type (not through the base)
    result = mapper.deserialize({"x": 1.0}, A)
    assert result == A(x=1.0)


def test_union_not_inherited_multi_level() -> None:
    """Union must not be inherited through deeper MRO chains (Base -> Middle -> Leaf)."""
    from databind.core.settings import get_class_settings

    @Union(style=Union.FLAT)
    @dataclasses.dataclass
    class Base:
        x: float = 0.0

    @Union.register(Base, "mid")
    @dataclasses.dataclass
    class Middle(Base):
        pass

    @dataclasses.dataclass
    class Leaf(Middle):
        pass

    # Union should be found on Base (directly applied) but not on Middle or Leaf
    assert list(get_class_settings(Base, Union)) != []
    assert list(get_class_settings(Middle, Union)) == []
    assert list(get_class_settings(Leaf, Union)) == []


def test_subclass_with_own_union() -> None:
    """A subclass that has its own @Union decorator should still have that setting found."""
    from databind.core.settings import get_class_settings

    @Union(style=Union.FLAT)
    @dataclasses.dataclass
    class Parent:
        x: float = 0.0

    @Union(style=Union.NESTED)
    @dataclasses.dataclass
    class Child(Parent):
        y: float = 0.0

    parent_unions = list(get_class_settings(Parent, Union))
    child_unions = list(get_class_settings(Child, Union))

    assert len(parent_unions) == 1
    assert parent_unions[0].style == Union.FLAT

    # Child should find its own Union (NESTED), not inherit the parent's (FLAT)
    assert len(child_unions) == 1
    assert child_unions[0].style == Union.NESTED


def test_serialize_defaults_on_field_annotation() -> None:
    from databind.core.settings import Priority
    from databind.json import dump

    @dataclasses.dataclass
    class Metadata:
        name: str
        namespace: t.Annotated[str, SerializeDefaults(False)] = ""
        labels: t.Dict[str, str] = dataclasses.field(default_factory=dict)
        annotations: t.Dict[str, str] = dataclasses.field(default_factory=dict)

    assert dump(Metadata(name="a"), Metadata) == {"name": "a", "labels": {}, "annotations": {}}
    assert dump(Metadata(name="a", namespace="default"), Metadata) == {
        "name": "a",
        "namespace": "default",
        "labels": {},
        "annotations": {},
    }

    # Field annotation SerializeDefaults(True) overrides schema-level SerializeDefaults(False).
    @dataclasses.dataclass
    class OverrideTrue:
        a: str = "x"
        b: t.Annotated[str, SerializeDefaults(True)] = "y"

    assert dump(OverrideTrue(), t.Annotated[OverrideTrue, SerializeDefaults(False)]) == {"b": "y"}
    assert dump(OverrideTrue(), OverrideTrue, settings=[SerializeDefaults(False)]) == {"b": "y"}

    # Schema-level annotation wins over lower-specificity global setting for unannotated fields.
    assert dump(
        OverrideTrue(),
        t.Annotated[OverrideTrue, SerializeDefaults(False)],
        settings=[SerializeDefaults(True)],
    ) == {"b": "y"}

    # High-priority global setting still overrides normal-priority field annotation.
    assert dump(
        Metadata(name="a"),
        Metadata,
        settings=[SerializeDefaults(True, priority=Priority.HIGH)],
    ) == {"name": "a", "namespace": "", "labels": {}, "annotations": {}}
