"""Cut the sample of DS-045409's content constraint from its answer recorded whole.

Eurostat's ``contentConstraintQuery`` of DS-045409, EU trade by CN8 code, answers about
1 MB, the tens of thousands of product codes the dataset holds, over the fixture cap of
256 KiB, and an XML document cut by its bytes is not well-formed (conventions §10). This
script reads that exchange recorded whole, as core's ``record`` writes it without
``max_bytes``, and writes ``tests/fixtures/content_constraint_query/DS-045409.json``: the
same exchange with its body cut by whole elements as the answer has them, every
``c:KeyValue`` of the cube region whole but ``product``'s, which keeps the codes of CN
chapter 12 (``KEPT``), oil seeds and oleaginous fruits, from ``12`` to ``12XXXXXX``. The
fixture is marked ``sample: true`` with the whole body's ``original_bytes`` and ``sha256``
(sdk-core ADR-0020, decision 6, as amended), which a later recording compares.

The cut works on the answer's text and re-serialises nothing: it leaves out the
``c:Value`` elements of ``product`` that do not start with ``KEPT`` and keeps every other
byte. It refuses an exchange that is already a part, a body without exactly one
``product`` key value, and a key value holding anything but its values; the parser tests
read the sample and so show that it is well-formed.

Usage::

    python3 scripts/cut_constraint_sample.py <recording> [--out <fixture>]

No request is sent.
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

from xippios.core.testing import load_fixture, write_fixture
from xippios.core.testing.fixtures import fixture_text

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "content_constraint_query" / "DS-045409.json"

CUT = "product"
"""The dimension whose codes the sample cuts."""

KEPT = "12"
"""The start of the codes of ``CUT`` that the sample keeps: CN chapter 12."""

FIXTURE_CAP = 256 * 1024
"""The most bytes of a fixture file (conventions §10)."""

KEY_VALUE = re.compile(r'<c:KeyValue id="(?P<id>[^"]*)">(?P<values>.*?)</c:KeyValue>', re.DOTALL)
VALUE = re.compile(r"<c:Value>(?P<code>[^<]*)</c:Value>")


def cut(body: str) -> str:
    """``body`` with the values of ``CUT`` that do not start with ``KEPT`` left out.

    Raises:
        ValueError: ``body`` holds no key value of ``CUT``, or more than one, or one that
            holds anything but its ``c:Value`` elements, one after another.
    """
    found = 0

    def keep(match: re.Match[str]) -> str:
        nonlocal found
        if match["id"] != CUT:
            return match[0]
        found += 1
        values = match["values"]
        if VALUE.sub("", values):
            raise ValueError(f"the key value {CUT!r} holds more than its values, one by one")
        kept = "".join(
            value[0] for value in VALUE.finditer(values) if value["code"].startswith(KEPT)
        )
        return f'<c:KeyValue id="{CUT}">{kept}</c:KeyValue>'

    sample = KEY_VALUE.sub(keep, body)
    if found != 1:
        raise ValueError(f"the body holds {found} key values of {CUT!r}, not one")
    return sample


def main(argv: list[str] | None = None) -> int:
    """Write the sample from the recording ``argv`` names; 0 on success, 1 on a refusal."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recording", type=Path, help="the exchange recorded whole")
    parser.add_argument("--out", type=Path, default=OUT, help="the fixture to write")
    args = parser.parse_args(argv)
    fixture = load_fixture(args.recording)
    response = fixture.response
    if response.truncated or response.sample or response.body_base64:
        sys.stderr.write(f"{args.recording}: not an answer recorded whole as text\n")
        return 1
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
        sys.stderr.write(f"{args.out}: {size} bytes, over the cap of {FIXTURE_CAP}\n")
        return 1
    write_fixture(written, args.out)
    kept = len(sample.encode("utf-8"))
    sys.stdout.write(f"{args.out}: {kept} of {len(whole)} bytes, {size} as a fixture\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
