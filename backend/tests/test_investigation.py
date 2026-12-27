import csv
import io
import random
import re
import struct
import zipfile
import zlib

import pytest

from app.content.investigation import generate, solve

IDS = [f"{group}-{number:02}" for group in ["FOR", "REV"] for number in range(1, 6)]


def sample(group, seed=2718):
    return generate(group, random.Random(seed))


@pytest.mark.parametrize("group", IDS)
def test_repeatable_independently_solvable_workbooks(group):
    assert sample(group) == sample(group)
    answers = set()
    for seed in range(24):
        files, answer, wrong, question = sample(group, seed)
        assert set(files) >= {"field_notes.txt"}
        assert all(re.fullmatch(r"[A-Za-z0-9_-]+\.[a-z0-9]+", name) for name in files)
        assert all(
            isinstance(v, bytes) and 0 < len(v) <= 65_536 for v in files.values()
        )
        assert len(question) > 25 and len(files["field_notes.txt"].decode()) > 120
        assert len(wrong) == 3 and len({answer, *wrong}) == 4
        assert all(re.fullmatch("[A-Z0-9-]{1,20}", s) for s in [answer, *wrong])
        evidence = {
            name: data for name, data in files.items() if name != "field_notes.txt"
        }
        assert solve(group, evidence) == answer
        answers.add(answer)
    assert len(answers) > 1


@pytest.mark.parametrize("group", IDS)
def test_empty_and_oversized_material_is_rejected(group):
    files, *_ = sample(group)
    for name in files.keys() - {"field_notes.txt"}:
        for invalid in [b"", bytes(65_537), b"\xff"]:
            with pytest.raises(ValueError):
                solve(group, {**files, name: invalid})


def test_unknown_id():
    with pytest.raises(ValueError):
        sample("X-00")
    with pytest.raises(ValueError):
        solve("X-00", {})


def test_forensic_header_checks_both_stride_and_count():
    files, answer, *_ = sample("FOR-01")
    damaged = files["sample.bin"]
    assert damaged[:3] == answer[:3].encode() and damaged[3] == 0
    changed = damaged[:6] + b"\xff\xff" + damaged[8:]
    with pytest.raises(ValueError):
        solve("FOR-01", {**files, "sample.bin": changed})


def test_png_crc_even_when_metadata_is_legible():
    files, answer, *_ = sample("FOR-02")
    data = files["tile.png"]
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    original = b"Station\0" + answer.encode()
    altered = original[:-1] + (b"1" if original[-1:] != b"1" else b"2")
    damaged = data.replace(original, altered)
    with pytest.raises(ValueError):
        solve("FOR-02", {"tile.png": damaged})
    end = damaged.index(altered) + len(altered)
    crc = struct.pack(">I", zlib.crc32(b"tEXt" + altered))
    fixed = damaged[:end] + crc + damaged[end + 4 :]
    assert solve("FOR-02", {"tile.png": fixed}) == altered.split(b"\0")[1].decode()


def _archive(entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return out.getvalue()


def test_archive_rejects_unsafe_member_without_extraction(monkeypatch):
    files, answer, *_ = sample("FOR-03")

    def forbid(*_a, **_kw):
        pytest.fail("archive must be read from memory")

    monkeypatch.setattr(zipfile.ZipFile, "extract", forbid)
    monkeypatch.setattr(zipfile.ZipFile, "extractall", forbid)
    assert solve("FOR-03", files) == answer
    with zipfile.ZipFile(io.BytesIO(files["archive.zip"])) as outer:
        a, b = outer.namelist()
        unsafe = _archive([("../outside.zip", outer.read(a)), (b, outer.read(b))])
        with pytest.raises(ValueError):
            solve("FOR-03", {"archive.zip": unsafe})


def test_log_clocks_and_per_agent_matching():
    files, answer, *_ = sample("FOR-04")
    log = files["access.csv"].decode()
    rows = list(csv.DictReader(log.splitlines()))
    assert len({r["at"][-6:] for r in rows}) > 1
    alias = log.replace(answer, "LAB-99999")
    assert solve("FOR-04", {"access.csv": alias.encode()}) == "LAB-99999"
    with pytest.raises(ValueError):
        solve("FOR-04", {"access.csv": log.replace(",429\n", ",200\n").encode()})


def test_stream_reordering_duplicates_and_damage():
    files, answer, *_ = sample("FOR-05")
    data = files["stream.pcap"]
    assert data.startswith(b"\xd4\xc3\xb2\xa1")
    assert answer.encode() not in data
    entries, pos = [], 24
    while pos < len(data):
        size = struct.unpack_from("<I", data, pos + 8)[0]
        entries.append(data[pos : pos + 16 + size])
        pos += 16 + size
    assert (
        solve("FOR-05", {"stream.pcap": data[:24] + b"".join(reversed(entries))})
        == answer
    )
    for changed in [data[:-1], data[:-1] + bytes([data[-1] ^ 1])]:
        with pytest.raises(ValueError):
            solve("FOR-05", {"stream.pcap": changed})


def test_state_walk_must_read_the_actual_supplied_events():
    files, *_ = sample("REV-01")
    table = list(csv.DictReader(files["states.csv"].decode().splitlines()))
    first = table[0]
    changed = {**files, "events.txt": (first["state"] + "\nRAIN\n").encode()}
    assert solve("REV-01", changed) == first["RAIN"]


def test_public_icon_layout_follows_the_printed_order():
    files, *_ = sample("REV-02")
    public = {
        r["slot"]: r["icon"]
        for r in csv.DictReader(files["icons.csv"].decode().splitlines())
    }
    assert solve("REV-02", {**files, "display.txt": b"D C A B\n"}) == "-".join(
        public[k] for k in "DCAB"
    )
    with pytest.raises(ValueError):
        solve("REV-02", {**files, "display.txt": b"A A A A\n"})


def test_schematic_trace_requires_valid_public_rows():
    files, *_ = sample("REV-03")
    trace = files["trace.csv"].splitlines(keepends=True)
    with pytest.raises(ValueError):
        solve("REV-03", {**files, "trace.csv": b"".join(trace[:-2])})


def test_printed_state_source_matches_the_diagram():
    files, *_ = sample("REV-01")
    assert b"def advance(" in files["state_source.txt"]
    with pytest.raises(ValueError):
        solve("REV-01", {**files, "state_source.txt": b"unrelated source"})


def test_trace_bytes_and_printed_rows_must_agree():
    traces = set()
    for seed in range(30):
        files, answer, *_ = sample("REV-03", seed)
        binary = files["trace.bin"]
        assert len(binary) == 16 and solve("REV-03", files) == answer
        traces.add(tuple(i for i in range(1, 16, 2) if binary[i]))
        with pytest.raises(ValueError):
            solve("REV-03", {**files, "trace.bin": binary[:-1] + b"\x01"})
    assert len(traces) >= 3


def test_batch_ledger_is_checked_as_well_as_unit_counts():
    files, *_ = sample("REV-04")
    assert b"remainder" in files["ledger.csv"]
    with pytest.raises(ValueError):
        solve("REV-04", {**files, "ledger.csv": b"batch,remainder\n"})


def test_stock_conservation_and_decimal_check():
    files, answer, *_ = sample("REV-04")
    rows = list(csv.DictReader(files["stock.csv"].decode().splitlines()))
    valid = []
    for row in rows:
        a, b, c, d, e = [
            int(row[k]) for k in ["opening", "arrived", "issued", "remaining", "tally"]
        ]
        if a + b - c == d and (a + 2 * b + 3 * c + 4 * d) % 10 == e:
            valid.append(row["batch"])
    assert valid == [answer]


def test_mock_section_map_offsets_and_non_executable_signature():
    files, *_ = sample("REV-05")
    model = files["sections.bin"]
    assert model.startswith(b"TBL!") and len(model) > 40
    with pytest.raises(ValueError):
        solve("REV-05", {"sections.bin": model[:8] + b"\xff\xff" + model[10:]})
