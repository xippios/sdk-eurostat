"""Cut the samples of Eurostat's navigation tree from its two answers recorded whole.

``categorySchemeQuery`` and ``categorisationQuery`` of the agency's ``all`` answer about
1.6 MB and 24 MB, over the fixture cap of 256 KiB, and an XML document cut by its bytes is not
well-formed (conventions §10). This script reads one of the two exchanges recorded whole, as
core's ``record`` writes it without ``max_bytes``, and writes
``tests/fixtures/category_scheme_query/all.json`` or
``tests/fixtures/categorisation_query/all.json``, by the operation that the recorded request
names: the same exchange with its body cut by whole elements as the answer has them.

- Of the category schemes it keeps those of ``KEPT_SCHEMES``, each whole, with every category
  below it.
- Of the categorisations it keeps those that place something in a category of
  ``KEPT_TARGETS``, each whole: datasets and pre-defined tables of the table of contents'
  folder ``apro_mk``, saved extractions, links to the Comext base's datasets, and tables of
  the tree that the table of contents lacks, some in a category that no scheme holds.

The fixture is marked ``sample: true`` with the whole body's ``original_bytes`` and ``sha256``
(sdk-core ADR-0020, decision 6, as amended), which a later recording compares.

The cut works on the answer's text and re-serialises nothing: it leaves out the other elements
of the kind and keeps every other byte. It refuses an exchange that is already a part or that
asks for another operation, and a body that lacks a scheme or a category the sample keeps. The
tests read the samples and so show that they are well-formed.

Usage::

    python3 scripts/cut_navigation_samples.py <recording> [--out <fixture>]

No request is sent.
"""

import argparse
import hashlib
import re
import sys
from collections.abc import Callable
from pathlib import Path

from xippios.core.testing import load_fixture, write_fixture
from xippios.core.testing.fixtures import fixture_text

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"

KEPT_SCHEMES = frozenset({"agric", "external", "t_agric", "t_external"})
"""The category schemes that the sample keeps: agriculture and international trade, in the
tree of the table of contents and in the one of pre-defined tables."""

KEPT_TARGETS = frozenset(
    {
        ("agric", "agr.apro_anip.apro_mk"),
        ("agric", "agr.aei.aei_sec"),
        ("external", "ext_go.ext_go_detail"),
        ("t_agric", "t_agr.t_apro.t_apro_mk"),
        ("t_external", "t_ext_go_lti.t_ext_go_lti_ext"),
    }
)
"""The categories whose categorisations the sample keeps, each by its scheme and its id."""

FIXTURE_CAP = 256 * 1024
"""The most bytes of a fixture file (conventions §10)."""

SCHEME = re.compile(r"<s:CategoryScheme (?P<attributes>[^>]*)>.*?</s:CategoryScheme>", re.DOTALL)
CATEGORISATION = re.compile(r"<s:Categorisation .*?</s:Categorisation>", re.DOTALL)
TARGET = re.compile(r"<s:Target><Ref (?P<attributes>[^>]*)/></s:Target>")


def _attribute(attributes: str, name: str) -> str:
    """The value of the attribute ``name`` in a start tag's text, ``""`` where it has none."""
    found = re.search(rf'(?:^|\s){name}="([^"]*)"', attributes)
    return "" if found is None else found[1]


def cut_schemes(body: str) -> str:
    """``body`` with the category schemes that ``KEPT_SCHEMES`` does not name left out.

    Raises:
        ValueError: ``body`` lacks a scheme that the sample keeps.
    """
    found = set()

    def keep(match: re.Match[str]) -> str:
        scheme = _attribute(match["attributes"], "id")
        if scheme not in KEPT_SCHEMES:
            return ""
        found.add(scheme)
        return match[0]

    sample = SCHEME.sub(keep, body)
    if found != KEPT_SCHEMES:
        raise ValueError(f"the body lacks the schemes {sorted(KEPT_SCHEMES - found)}")
    return sample


def cut_categorisations(body: str) -> str:
    """``body`` with the categorisations of a category not in ``KEPT_TARGETS`` left out.

    Raises:
        ValueError: A categorisation has no target, or ``body`` places nothing in a category
            that the sample keeps.
    """
    found = set()

    def keep(match: re.Match[str]) -> str:
        target = TARGET.search(match[0])
        if target is None:
            raise ValueError("a categorisation has no target")
        attributes = target["attributes"]
        category = (_attribute(attributes, "maintainableParentID"), _attribute(attributes, "id"))
        if category not in KEPT_TARGETS:
            return ""
        found.add(category)
        return match[0]

    sample = CATEGORISATION.sub(keep, body)
    if found != KEPT_TARGETS:
        raise ValueError(f"the body places nothing in {sorted(KEPT_TARGETS - found)}")
    return sample


CUTS: dict[str, tuple[Callable[[str], str], Path]] = {
    "/sdmx/2.1/categoryscheme/": (cut_schemes, FIXTURES / "category_scheme_query" / "all.json"),
    "/sdmx/2.1/categorisation/": (
        cut_categorisations,
        FIXTURES / "categorisation_query" / "all.json",
    ),
}
"""The cut of each operation and the fixture it writes, by the path that a request holds."""


def main(argv: list[str] | None = None) -> int:
    """Write the sample from the recording ``argv`` names; 0 on success, 1 on a refusal."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recording", type=Path, help="the exchange recorded whole")
    parser.add_argument("--out", type=Path, help="the fixture to write, by default the sample's")
    args = parser.parse_args(argv)
    fixture = load_fixture(args.recording)
    response = fixture.response
    if response.truncated or response.sample or response.body_base64:
        sys.stderr.write(f"{args.recording}: not an answer recorded whole as text\n")
        return 1
    named = [cut for path, cut in CUTS.items() if path in fixture.request.url]
    if not named:
        sys.stderr.write(f"{args.recording}: a recording of neither query\n")
        return 1
    ((cut, default),) = named
    out: Path = args.out or default
    whole = response.body.encode("utf-8")
    try:
        sample = cut(response.body)
    except ValueError as exc:
        sys.stderr.write(f"{args.recording}: {exc}\n")
        return 1
    written = fixture.model_copy(
        update={
            "response": response.model_copy(
                update={
                    "body": sample,
                    "sample": True,
                    "original_bytes": len(whole),
                    "sha256": hashlib.sha256(whole).hexdigest(),
                }
            )
        }
    )
    size = len(fixture_text(written).encode("utf-8"))
    if size > FIXTURE_CAP:
        sys.stderr.write(f"{out}: {size} bytes, over the cap of {FIXTURE_CAP}\n")
        return 1
    write_fixture(written, out)
    kept = len(sample.encode("utf-8"))
    sys.stdout.write(f"{out}: {kept} of {len(whole)} bytes, {size} as a fixture\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
