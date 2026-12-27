"""Synthetic files and independent, bounded readers for the five evidence labs."""

import io
import re
import zipfile
import zlib
from collections import defaultdict
from datetime import UTC, datetime, timedelta, timezone
from struct import pack, unpack_from

from .investigation import check, csv_bytes, labels, read_csv, unique

FORMATS = ("magic", "version", "row_size")


def _header_case(rng):
    options = ["MAPA", "MAPB", "MAPC", "MAPD"]
    rng.shuffle(options)
    formats = [
        (value, index // 2 + 1, 4 + 2 * (index % 2))
        for index, value in enumerate(options)
    ]
    answer, version, stride = rng.choice(formats)
    count = rng.randint(4, 9)
    data = pack("<4sBBH", b"MAP\0", version, stride, count)
    for _ in range(count):
        data += b"".join(pack("<H", rng.randint(50, 980)) for _ in range(stride // 2))
    rng.shuffle(formats)
    return (
        {"sample.bin": data, "formats.csv": csv_bytes(FORMATS, formats)},
        answer,
        options,
        "측량 파일 sample.bin의 네 번째 바이트가 00으로 바뀌었습니다. 원래 파일의 4글자 서명을 찾으세요.",
        [
            "실습용 지도 형식 네 가지를 formats.csv에 정리했습니다. 파일명만으로는 구분할 수 없습니다. 원본을 수정하지 말고 16진수 보기에서 첫 8바이트를 기록하세요.",
            "오프셋은 0부터 셉니다. 0~3은 ASCII 서명, 4는 버전, 5는 한 행의 바이트 수입니다. 6~7에는 행 수가 작은 자리부터 저장됩니다. 예를 들어 05 00은 5행입니다.",
            "8부터는 측량값이 이어집니다. 파일 크기가 8 + 행 수 × 행 크기인지 확인하세요. 표에서 서명 앞 세 글자와 버전, 행 크기가 모두 일치하는 형식을 고릅니다.",
        ],
    )


def _read_header(files):
    data = files["sample.bin"]
    signature, version, stride, count = unpack_from("<4sBBH", data)
    check(signature[3] == 0 and count and stride and len(data) == 8 + count * stride)
    formats = read_csv(files["formats.csv"], FORMATS, 4)
    return unique(
        magic
        for magic, v, w in formats
        if re.fullmatch("[A-Z]{4}", magic)
        and magic[:3].encode() == signature[:3]
        and (int(v), int(w)) == (version, stride)
    )


PNG = b"\x89PNG\r\n\x1a\n"


def _chunk(tag, content):
    return (
        pack(">I", len(content)) + tag + content + pack(">I", zlib.crc32(tag + content))
    )


def _tile_case(rng):
    codes = labels(rng, "BAY")
    tags = ["Region", "Station", "Studio", "Cabinet"]
    rng.shuffle(tags)
    records = [
        _chunk(b"tEXt", name.encode() + b"\0" + code.encode())
        for name, code in zip(tags, codes, strict=True)
    ]
    width = 32
    header = _chunk(b"IHDR", pack(">IIBBBBB", width, width, 8, 2, 0, 0, 0))
    colors = [b"\x0e\x24\x36", b"\x36\xcf\xa4", b"\xf9\xc3\x6a"]
    phase = rng.randrange(3)
    pixels = b"".join(
        b"\0"
        + b"".join(colors[((x // 4) + (y // 4) + phase) % 3] for x in range(width))
        for y in range(width)
    )
    image = (
        PNG
        + header
        + records[0]
        + records[1]
        + _chunk(b"IDAT", zlib.compress(pixels, 0))
    )
    image += records[2] + records[3] + _chunk(b"IEND", b"")
    return (
        {"tile.png": image},
        codes[tags.index("Station")],
        codes,
        "tile.png에서 CRC를 확인한 뒤 Station이라는 이름으로 기록된 관측소 코드를 찾으세요.",
        [
            "그림에는 격자 무늬만 보입니다. PNG를 다시 저장하면 부가 정보가 사라질 수 있으므로 원본을 읽기 전용으로 여세요.",
            "처음 8바이트는 서명입니다. 각 청크는 길이 4바이트, 유형 4바이트, 해당 길이만큼의 데이터, CRC 4바이트 순입니다. 길이와 CRC는 큰 자리부터 저장됩니다.",
            "CRC-32 검사 범위는 유형과 데이터입니다. 길이는 넣지 않습니다. PNG 구조를 표시하는 도구에서 CRC 결과를 확인하고 IDAT 앞뒤의 tEXt 청크를 모두 살펴보세요.",
            "tEXt 안에서 00 앞은 이름이고 뒤는 값입니다. 다른 세 이름의 코드와 혼동하지 마세요. CRC가 일치해도 제작자의 신원까지 확인되는 것은 아닙니다.",
        ],
    )


def _read_tile(files):
    data = files["tile.png"]
    check(data.startswith(PNG))
    pos = len(PNG)
    fields, order = {}, []
    while pos < len(data):
        size, tag = unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        check(end + 4 <= len(data) and len(order) < 7)
        content = data[pos + 8 : end]
        check(unpack_from(">I", data, end)[0] == zlib.crc32(tag + content))
        order.append(tag)
        if tag == b"IHDR":
            check(content == pack(">IIBBBBB", 32, 32, 8, 2, 0, 0, 0))
        elif tag == b"tEXt":
            key, sep, value = content.partition(b"\0")
            check(
                key
                and sep
                and key not in fields
                and re.fullmatch(rb"BAY-[0-9]{4}", value)
            )
            fields[key] = value.decode("ascii")
        elif tag == b"IDAT":
            decoder = zlib.decompressobj()
            pixels = decoder.decompress(content, 32 * 97 + 1)
            check(decoder.eof and not decoder.unused_data and len(pixels) == 32 * 97)
            check(not any(pixels[::97]))
        elif tag == b"IEND":
            check(not size and end + 4 == len(data))
        else:
            raise ValueError("지원하지 않는 청크입니다.")
        pos = end + 4
    check(order == [b"IHDR", b"tEXt", b"tEXt", b"IDAT", b"tEXt", b"tEXt", b"IEND"])
    return fields[b"Station"]


def _archive(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_STORED) as archive:
        for name, stamp, body in entries:
            info = zipfile.ZipInfo(name, stamp.timetuple()[:6])
            info.create_system = 0
            archive.writestr(info, body)
    return buffer.getvalue()


def _archive_case(rng):
    options = labels(rng, "NOTE")
    day = datetime(2026, 4, rng.randint(1, 24), 9)
    stamps = [day + timedelta(seconds=2 * n) for n in rng.sample(range(1800), 4)]
    ordered = sorted(zip(stamps, options, strict=True))
    inner = []
    for index, key in enumerate("AB"):
        docs = [
            (
                options[i] + ".txt",
                stamps[i],
                f"Chart {i + 1} / contour review\n".encode(),
            )
            for i in (2 * index, 2 * index + 1)
        ]
        # The outer timestamps refer to packaging, not document modification.
        is_latest = ordered[-1][1] + ".txt" in {entry[0] for entry in docs}
        inner.append(
            (
                f"BOX-{key}.zip",
                day + timedelta(hours=1 if is_latest else 2),
                _archive(docs),
            )
        )
    return (
        {"archive.zip": _archive(inner)},
        ordered[-1][1],
        options,
        "archive.zip 안에 든 ZIP 두 개의 문서 네 건 중 마지막으로 수정된 문서를 찾으세요. 확장자는 빼고 답하세요.",
        [
            "바깥 ZIP에 보이는 시각은 두 묶음을 포장한 시각입니다. 각 묶음 안의 .txt 파일에 기록된 수정 시각으로 문서 순서를 정하세요.",
            "이 실습의 ZIP 날짜와 시각은 전부 같은 지역 기준입니다. ZIP의 기본 시간 필드는 2초 단위입니다. 파일별로 묶음 이름, 문서 이름, 날짜와 초 단위 시각을 한 줄씩 적으세요.",
            "압축 프로그램에서 내부 목록만 조회합니다. 디스크에 일괄로 풀 필요가 없습니다. 경로 구분자가 있는 이름이나 예상보다 큰 항목은 열지 마세요. 압축을 푼 뒤의 파일 시각은 원래 기록과 다를 수 있습니다.",
        ],
    )


def _members(data, pattern, limit):
    check(len(data) <= 16_384 and data.startswith(b"PK\x03\x04"))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        check(len(entries) == 2 and len({i.filename for i in entries}) == 2)
        for entry in entries:
            check(re.fullmatch(pattern, entry.orig_filename))
            check(not entry.flag_bits and entry.compress_type == zipfile.ZIP_STORED)
            check(
                entry.compress_size == entry.file_size and 0 < entry.file_size <= limit
            )
            check(((entry.external_attr >> 16) & 0o170000) in (0, 0o100000))
            with archive.open(entry, "r") as src:
                content = src.read(limit + 1)
            check(len(content) == entry.file_size)
            yield entry.filename, datetime(*entry.date_time), content


def _read_archive(files):
    documents = {}
    for _, _, nested in _members(files["archive.zip"], r"BOX-[AB]\.zip", 4096):
        for name, stamp, _ in _members(nested, r"NOTE-[0-9]{4}\.txt", 256):
            check(name not in documents)
            documents[name] = stamp
    latest = max(documents.values())
    return unique(name[:-4] for name, stamp in documents.items() if stamp == latest)


LOG = ("at", "station", "agent", "resource", "status")


def _log_case(rng):
    options = labels(rng, "LAB")
    rows = []
    begin = datetime(2026, 6, rng.randint(1, 24), 1, 50, tzinfo=UTC)
    shifts = [timezone(timedelta(hours=h)) for h in (-4, 0, 9)]
    for index, station in enumerate(options):
        sequence = [200, 404, 429, 503, 204]
        offsets = [-5, 0, rng.randint(15, 30), rng.randint(40, 88), 130]
        if index == 1:
            sequence[2] = 304
        if index == 2:
            offsets[3] = 114
        for step, status in enumerate(sequence):
            agent = "Meter/2" if index == 3 and step == 2 else "Recorder/3"
            timestamp = begin + timedelta(seconds=offsets[step] + 14 * index)
            local = timestamp.astimezone(shifts[(step + index) % 3])
            rows.append((local.isoformat(), station, agent, "sensor-chart", status))
    rng.shuffle(rows)
    return (
        {"access.csv": csv_bytes(LOG, rows)},
        options[0],
        options,
        "access.csv에서 Recorder/3의 상태 코드가 90초 안에 404 → 429 → 503으로 연이어 바뀐 관측소를 찾으세요.",
        [
            "관측소 수집 장비가 남긴 합성 웹 기록입니다. 시각 at은 UTC와의 차이를 포함합니다. 예를 들어 10시 30분 +09:00은 UTC 01시 30분입니다. 날짜가 바뀌는 경우도 확인하세요.",
            "station과 agent가 같은 요청만 모으고 UTC 시각으로 다시 정렬하세요. 다른 장비 기록을 한 흐름에 합치거나 같은 장비의 중간 응답을 지우지 마세요.",
            "세 응답이 연속하는지 먼저 확인하고, 첫 응답과 마지막 응답의 시각 차이가 90초 이하인지 검산하세요. 상태 코드 하나만 보고 원인을 단정할 수는 없습니다.",
        ],
    )


def _read_log(files):
    streams = defaultdict(list)
    for stamp, station, agent, resource, status in read_csv(
        files["access.csv"], LOG, 20
    ):
        instant = datetime.fromisoformat(stamp)
        check(
            instant.tzinfo
            and re.fullmatch("LAB-[0-9]{4,5}", station)
            and resource == "sensor-chart"
        )
        check(
            agent in ("Meter/2", "Recorder/3") and re.fullmatch("[1-5][0-9]{2}", status)
        )
        if agent == "Recorder/3":
            streams[station].append((instant.astimezone(UTC), int(status)))
    matches = []
    for station, events in streams.items():
        events.sort()
        check(len({stamp for stamp, _ in events}) == len(events))
        for index in range(len(events) - 2):
            group = events[index : index + 3]
            if [s for _, s in group] == [404, 429, 503] and group[-1][0] - group[0][
                0
            ] <= timedelta(seconds=90):
                matches.append(station)
    return unique(matches)


CLIENT = bytes([192, 0, 2, 12])
COUNTER = bytes([198, 51, 100, 18])
PCAP = pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)


def _checksum(data):
    padded = data + b"\0" * (len(data) % 2)
    total = sum(padded[::2]) * 256 + sum(padded[1::2])
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return ~total & 65535


def _segment(seq, payload, reverse=False, sport=41000, dport=9000):
    source, target = CLIENT, COUNTER
    left, right = bytes.fromhex("02000000000a"), bytes.fromhex("02000000000b")
    if reverse:
        source, target, sport, dport, left, right = (
            target,
            source,
            dport,
            sport,
            right,
            left,
        )
    tcp = pack("!HHIIBBHHH", sport, dport, seq, 1, 80, 24, 8192, 0, 0) + payload
    pseudo = source + target + pack("!BBH", 0, 6, len(tcp))
    tcp = tcp[:16] + pack("!H", _checksum(pseudo + tcp)) + tcp[18:]
    ip = pack("!BBHHHBBH", 69, 0, 20 + len(tcp), 5, 0x4000, 64, 6, 0) + source + target
    return (
        right + left + b"\x08\x00" + ip[:10] + pack("!H", _checksum(ip)) + ip[12:] + tcp
    )


def _stream_case(rng):
    options = labels(rng, "CRATE")
    payload = ("SHIP=" + options[0] + "\n").encode()
    base = rng.randint(1000, 5000)
    parts = [_segment(base + n, payload[n : n + 4]) for n in range(0, len(payload), 4)]
    packets = [
        parts[1],
        _segment(4500, b"READY", reverse=True),
        parts[0],
        _segment(base, b"PING", dport=9001),
        parts[1],
        parts[3],
        _segment(base + 4, b"WAIT", sport=41001),
        parts[2],
    ]
    records = [
        pack("<IIII", 1770000000, n * 2200, len(frame), len(frame)) + frame
        for n, frame in enumerate(packets)
    ]
    return (
        {"stream.pcap": PCAP + b"".join(records)},
        options[0],
        options,
        "stream.pcap에서 192.0.2.12의 41000번 포트가 198.51.100.18의 9000번 포트로 보낸 SHIP 값을 찾으세요.",
        [
            "이 파일은 창고 출고 현황을 본뜬 오프라인 표본입니다. PCAP 파일을 패킷 뷰어로 열기만 하세요. 장치 연결이나 전송은 필요하지 않습니다.",
            "TCP 출발지와 목적지의 주소, 포트 네 항목을 모두 맞추세요. 같은 주소를 쓰는 별도 연결과 반대 방향 응답이 섞여 있습니다.",
            "선택한 세그먼트마다 시퀀스 번호와 본문을 적으세요. 번호가 같은 재전송을 한 번만 남기고 번호가 작은 순으로 붙입니다. 다음 번호는 앞 번호에 앞 본문의 바이트 수를 더한 값입니다.",
            "이 표본의 각 Ethernet 프레임은 IP 헤더가 14, TCP 헤더가 34, 본문이 54바이트 지점에서 시작합니다. SHIP= 뒤부터 줄바꿈 전까지가 상자 번호입니다.",
        ],
    )


def _read_stream(files):
    data = files["stream.pcap"]
    check(data.startswith(PCAP))
    pos, fragments, count = len(PCAP), {}, 0
    while pos < len(data):
        _, usec, size, original = unpack_from("<IIII", data, pos)
        count += 1
        pos += 16
        check(
            count <= 32
            and usec < 1_000_000
            and 54 < size == original <= 512
            and pos + size <= len(data)
        )
        segment = data[pos : pos + size]
        pos += size
        ip, tcp = segment[14:34], segment[34:]
        check(
            segment[12:14] == b"\x08\x00"
            and ip[0] == 69
            and ip[9] == 6
            and _checksum(ip) == 0
        )
        check(
            unpack_from("!H", ip, 2)[0] == len(ip) + len(tcp)
            and not (unpack_from("!H", ip, 6)[0] & 0x3FFF)
        )
        check(
            tcp[12] >> 4 == 5
            and _checksum(ip[12:] + pack("!BBH", 0, 6, len(tcp)) + tcp) == 0
        )
        src, dst, seq = unpack_from("!HHI", tcp)
        if (ip[12:16], ip[16:], src, dst) == (CLIENT, COUNTER, 41000, 9000):
            check(fragments.setdefault(seq, tcp[20:]) == tcp[20:])
    check(fragments)
    message, expected = bytearray(), min(fragments)
    for seq, piece in sorted(fragments.items()):
        check(seq == expected)
        message.extend(piece)
        expected += len(piece)
    match = re.fullmatch(rb"SHIP=(CRATE-[0-9]{4})\n", message)
    check(match)
    return match[1].decode()


LESSONS = {
    "FOR-01": (_header_case, _read_header),
    "FOR-02": (_tile_case, _read_tile),
    "FOR-03": (_archive_case, _read_archive),
    "FOR-04": (_log_case, _read_log),
    "FOR-05": (_stream_case, _read_stream),
}
