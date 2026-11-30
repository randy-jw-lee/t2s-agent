"""테이블 카탈로그를 읽는다."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TableEntry:
    name: str
    description: str
    columns: tuple[str, ...]


@dataclass(frozen=True)
class Catalog:
    text: str
    tables: dict[str, TableEntry]

    def resolve(self, name: str) -> str | None:
        """대소문자를 무시하고 카탈로그에 적힌 테이블 이름을 찾는다."""
        key = name.lower()
        return next((t for t in self.tables if t.lower() == key), None)

    def schema(self) -> dict[str, list[str]]:
        return {n: list(t.columns) for n, t in self.tables.items()}


def parse_catalog(text: str) -> Catalog:
    """`- 이름 | 설명 | 컬럼, ...` 줄을 테이블로 읽는다.

    설명에 ` | ` 가 들어갈 수 있어 첫 구분자와 마지막 구분자로 자른다.
    """
    tables: dict[str, TableEntry] = {}
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.startswith("- "):
            continue
        body = line[2:]
        name, _, rest = body.partition(" | ")
        description, sep, cols = rest.rpartition(" | ")
        columns = tuple(c.strip() for c in cols.split(",") if c.strip())
        name = name.strip()
        if not sep or not name or not columns:
            raise ValueError(
                f"카탈로그 {lineno}번째 줄을 읽을 수 없다: {line!r}"
            )
        prior = next((t for t in tables if t.lower() == name.lower()), None)
        if prior is not None:
            raise ValueError(
                f"카탈로그 {lineno}번째 줄의 {name!r} 이 "
                f"앞의 {prior!r} 와 겹친다"
            )
        tables[name] = TableEntry(name, description.strip(), columns)
    return Catalog(text, tables)
