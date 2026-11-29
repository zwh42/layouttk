"""Layer identifiers and typed GDSII/OASIS properties."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from enum import StrEnum
from fractions import Fraction
from typing import NamedTuple, Self, overload


class Layer(NamedTuple):
    """Physical layer number and datatype (or texttype) as stored in the file."""

    number: int
    datatype: int = 0

    # A Layer operand requests a set union even though Layer is tuple-like.
    @overload  # type: ignore[override]
    def __add__(self, other: Layer | LayerSet) -> LayerSet: ...

    @overload
    def __add__(self, other: tuple) -> LayerSet | tuple: ...

    def __add__(self, other: Layer | LayerSet | tuple) -> LayerSet | tuple:
        if isinstance(other, (Layer, LayerSet)):
            return self | other
        if isinstance(other, tuple):
            return tuple.__add__(self, other)
        return NotImplemented

    def __or__(self, other: Layer | LayerSet) -> LayerSet:
        return LayerSet(self).__or__(other)

    def __and__(self, other: Layer | LayerSet) -> LayerSet:
        return LayerSet(self).__and__(other)

    def __sub__(self, other: Layer | LayerSet) -> LayerSet:
        return LayerSet(self).__sub__(other)

    def __xor__(self, other: Layer | LayerSet) -> LayerSet:
        return LayerSet(self).__xor__(other)


class LayerSet(frozenset[Layer]):
    """Immutable selection of distinct layer/type pairs for filters.

    With a Layer or LayerSet, + and | select the union, & the intersection,
    - the difference, and ^ the symmetric difference.
    """

    __slots__ = ()

    def __new__(cls, layers: Layer | Iterable[tuple[int, int]] = ()) -> Self:
        pairs = (layers,) if isinstance(layers, Layer) else layers
        return super().__new__(cls, (Layer(n, t) for n, t in pairs))

    def _combine(
        self,
        other: Layer | LayerSet,
        operation: Callable[[frozenset[Layer], Iterable[Layer]], frozenset[Layer]],
    ) -> Self:
        if not isinstance(other, (Layer, LayerSet)):
            return NotImplemented
        tags = (other,) if isinstance(other, Layer) else other
        return frozenset.__new__(type(self), operation(self, tags))

    # Typed operators compose only layer selections.
    def __or__(self, other: Layer | LayerSet) -> Self:  # type: ignore[override]
        return self._combine(other, frozenset.union)

    __add__ = __or__

    def __and__(self, other: Layer | LayerSet) -> Self:  # type: ignore[override]
        return self._combine(other, frozenset.intersection)

    def __sub__(self, other: Layer | LayerSet) -> Self:  # type: ignore[override]
        return self._combine(other, frozenset.difference)

    def __xor__(self, other: Layer | LayerSet) -> Self:  # type: ignore[override]
        return self._combine(other, frozenset.symmetric_difference)


class TableRef(NamedTuple):
    """Bind a property name or string value to a numbered OASIS table entry.

    Define the entry using Layout.set_table_properties(..., reference=...).
    Use bytes for a binary value and str for ASCII, NAME, or a property name.
    """

    value: str | bytes
    reference: int


class ValueType(StrEnum):
    UNSIGNED = "unsigned"
    SIGNED = "signed"
    REAL = "real"
    RATIO = "ratio"
    ASCII = "ascii"
    BINARY = "binary"
    NAME = "name"


class PropertyValue(NamedTuple):
    """One typed OASIS value. For RATIO use (negative, numerator, denominator)."""

    kind: ValueType
    value: int | float | str | bytes | TableRef | tuple[bool, int, int]


class Property(NamedTuple):
    """Ordered property values. Multiple properties can have the same name."""

    name: str | TableRef
    standard: bool
    values: list[PropertyValue]

    @classmethod
    def gds(cls, attribute: int, value: bytes) -> Self:
        """Build the standard OASIS carrier for a numeric GDSII attribute."""
        if isinstance(attribute, bool) or not isinstance(attribute, int):
            raise TypeError("attribute must be an integer")
        if not 0 <= attribute <= 65535:
            raise ValueError("attribute must fit the 16-bit GDSII field")
        if not isinstance(value, bytes):
            raise TypeError("value must be bytes")
        return cls(
            "S_GDS_PROPERTY",
            True,
            [
                PropertyValue(ValueType.UNSIGNED, attribute),
                PropertyValue(ValueType.BINARY, value),
            ],
        )

    @classmethod
    def named(
        cls,
        name: str | TableRef,
        *values: int | float | str | bytes | TableRef | Fraction | PropertyValue,
    ) -> Self:
        """Build a user property. Supply PropertyValue to choose a specific wire type."""

        def typed(
            value: int | float | str | bytes | TableRef | Fraction | PropertyValue,
        ) -> PropertyValue:
            if isinstance(value, PropertyValue):
                return value
            if isinstance(value, TableRef):
                if isinstance(value.value, str):
                    return PropertyValue(ValueType.ASCII, value)
                if isinstance(value.value, bytes):
                    return PropertyValue(ValueType.BINARY, value)
                raise TypeError("TableRef.value must be str or bytes")
            if isinstance(value, bool):
                raise TypeError("OASIS has no boolean property type")
            if isinstance(value, int):
                return PropertyValue(
                    ValueType.SIGNED if value < 0 else ValueType.UNSIGNED, value
                )
            if isinstance(value, Fraction):
                return PropertyValue(
                    ValueType.RATIO,
                    (value < 0, abs(value.numerator), value.denominator),
                )
            if isinstance(value, float):
                return PropertyValue(ValueType.REAL, value)
            if isinstance(value, str):
                return PropertyValue(ValueType.ASCII, value)
            if isinstance(value, bytes):
                return PropertyValue(ValueType.BINARY, value)
            raise TypeError(f"unsupported OASIS property value {type(value).__name__}")

        return cls(name, False, [typed(value) for value in values])


def _from_native(properties: list[tuple]) -> list[Property]:
    return [
        Property(
            name, standard, [PropertyValue(ValueType(kind), v) for kind, v in values]
        )
        for name, standard, values in properties
    ]
