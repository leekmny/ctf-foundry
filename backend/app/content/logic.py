"""Read-only diagrams, a printed stack trace and a non-executable section model."""

import re
from struct import pack, unpack_from

from .investigation import check, csv_bytes, labels, read_csv, unique

STATES = ("CLOUD", "BAY", "RIDGE", "GROVE")
EVENTS = ("SUN", "FOG", "RAIN")


def _state_source(records):
    rows = ["NEXT = {"]
    for name, *targets in records:
        rows.append(f"    {name!r}: {dict(zip(EVENTS, targets, strict=True))!r},")
    rows.extend(
        ["}", "", "def advance(state, weather):", "    return NEXT[state][weather]", ""]
    )
    return "\n".join(rows).encode("ascii")


def _state_case(rng):
    # Each column is a cycle. No condition leads to a dead end.
    order = rng.sample(STATES, 4)
    jumps = rng.sample([1, 2, 3], 3)
    records = [
        (state, *(order[(i + jump) % 4] for jump in jumps))
        for i, state in enumerate(order)
    ]
    rng.shuffle(records)
    start = rng.randrange(4)
    events = rng.choices(EVENTS, k=7)
    offset = sum(jumps[EVENTS.index(e)] for e in events)
    text = order[start] + "\n" + " ".join(events) + "\n"
    return (
        {
            "states.csv": csv_bytes(("state", *EVENTS), records),
            "state_source.txt": _state_source(records),
            "events.txt": text.encode(),
        },
        order[(start + offset) % 4],
        STATES,
        "events.txt에 적힌 시작점에서 날씨 표식을 왼쪽부터 한 번씩 적용하세요. 마지막 표식 뒤의 관측 지점은 어디인가요?",
        [
            "state_source.txt는 상태 전이 함수를 Python으로 적은 읽기 전용 예시입니다. 실행할 필요가 없습니다. NEXT 표의 바깥 키는 현재 지점, 안쪽 키는 날씨입니다.",
            "기상 모형의 이동 규칙은 states.csv에 있습니다. state 열은 현재 지점이고 SUN, FOG, RAIN 열은 각각 햇빛, 안개, 비가 관측됐을 때의 다음 지점입니다.",
            "events.txt의 첫 줄을 현재 지점으로 적고 둘째 줄의 첫 표식을 읽으세요. 표에서 현재 지점의 행과 표식의 열이 만나는 칸을 찾습니다. 그 칸의 지점으로 옮겨 다음 표식을 처리하세요.",
            "표식을 읽을 때마다 순번, 이동 전 지점, 날씨, 이동 후 지점을 기록하면 잘못 읽은 단계를 다시 확인할 수 있습니다. 같은 날씨가 연이어 나타나도 각 표식을 따로 적용합니다.",
        ],
    )


def _read_state(files):
    rows = read_csv(files["states.csv"], ("state", *EVENTS), 4)
    check(_state_source(rows) == files["state_source.txt"])
    transitions = {
        state: dict(zip(EVENTS, values, strict=True)) for state, *values in rows
    }
    check(set(transitions) == set(STATES))
    check(
        all(
            value in STATES
            for values in transitions.values()
            for value in values.values()
        )
    )
    first, stream = files["events.txt"].decode("ascii").splitlines()
    events = stream.split()
    check(first in transitions and 1 <= len(events) <= 32)
    current = first
    for event in events:
        current = transitions[current][event]
    return current


ICONS = ("LEAF", "STAR", "SUN", "BIRD", "MOON", "HILL", "SHIP", "WAVE")


def _display_case(rng):
    symbols = rng.sample(ICONS, 4)
    slots = rng.sample("ABCD", 4)
    records = list(zip(slots, symbols, strict=True))
    rng.shuffle(records)
    options = ["-".join(symbols[i:] + symbols[:i]) for i in range(4)]
    return (
        {
            "icons.csv": csv_bytes(("slot", "icon"), records),
            "display.txt": (" ".join(slots) + "\n").encode(),
        },
        options[0],
        options,
        "공개 안내판의 배치도 display.txt를 따라 아이콘 이름을 왼쪽부터 읽으세요. 네 이름을 하이픈으로 연결하세요.",
        [
            "이 자료는 전시실 표지판을 다시 배치하는 공개 작업표입니다. icons.csv의 slot은 칸 이름이고 icon은 그 칸에 놓인 그림의 영문 이름입니다.",
            "표의 행이 적힌 순서와 안내판의 칸 순서는 다를 수 있습니다. 빈칸 네 개를 그리고 display.txt의 글자를 순서대로 옮겨 적으세요. 각 칸의 글자를 표에서 찾아 아래에 그림 이름을 적습니다.",
            "각 그림은 한 번만 등장합니다. 네 칸을 모두 채웠는지 확인한 뒤 공백 없이 연결하세요. 이름 철자와 대문자는 원래 표를 따릅니다.",
        ],
    )


def _read_display(files):
    pairs = read_csv(files["icons.csv"], ("slot", "icon"), 4)
    layout = dict(pairs)
    order = files["display.txt"].decode("ascii").split()
    check(sorted(order) == sorted(layout) == list("ABCD"))
    check(len(set(layout.values())) == 4 and set(layout.values()) <= set(ICONS))
    return "-".join(layout[slot] for slot in order)


ACTIONS = ("CARD", "JOIN", "COPY", "READ")
DIAGRAMS = (
    ("CARD", "CARD", "JOIN", "COPY", "JOIN", "CARD", "JOIN", "READ"),
    ("CARD", "COPY", "JOIN", "CARD", "CARD", "JOIN", "JOIN", "READ"),
    ("CARD", "CARD", "COPY", "JOIN", "JOIN", "CARD", "JOIN", "READ"),
    ("CARD", "CARD", "CARD", "COPY", "JOIN", "JOIN", "JOIN", "READ"),
)


def _encode_trace(rows):
    return b"".join(
        pack("BB", int(code), 0 if value == "-" else int(value))
        for _, code, value in rows
    )


def _trace_case(rng):
    marks = dict(zip(ACTIONS, rng.sample(range(10, 100), 4), strict=True))
    legend = [(code, name) for name, code in marks.items()]
    rng.shuffle(legend)
    a, b, c = rng.randint(5, 16), rng.randint(5, 16), rng.randint(1, 4)
    index = rng.randrange(len(DIAGRAMS))
    amounts = iter((a, b, c))
    trace = [
        (i, marks[name], next(amounts) if name == "CARD" else "-")
        for i, name in enumerate(DIAGRAMS[index], 1)
    ]
    result = a + b + c + (a + b, a, b, c)[index]
    options = [str(v) for v in (result, a + b + c, result - 1, 2 * (a + b + c))]
    if len(set(options)) != 4:
        options[2] = str(result + 1)
    return (
        {
            "legend.csv": csv_bytes(("mark", "action"), legend),
            "trace.csv": csv_bytes(("step", "mark", "units"), trace),
            "trace.bin": _encode_trace(trace),
        },
        str(result),
        options,
        "카드 더미 모형의 여덟 장면을 따라가세요. 마지막 READ 장면에서 기록칸 R에 옮겨 적을 수를 구하세요.",
        [
            "trace.bin의 16바이트는 장면마다 표식 번호와 수량을 한 바이트씩 순서대로 담습니다. 수량이 없는 장면의 두 번째 바이트는 0입니다. 관찰표와 대조해 보세요.",
            "trace.csv의 step은 장면 순서, mark는 표식 번호입니다. 번호가 뜻하는 행동은 legend.csv에 공개되어 있습니다. units는 새 카드에 쓰인 수이며 대시 표시는 수가 필요 없다는 뜻입니다.",
            "빈 더미로 시작합니다. CARD에서는 수가 적힌 카드 한 장을 맨 위에 놓습니다. JOIN에서는 위의 두 장을 꺼내 두 수를 더한 카드 한 장으로 바꿉니다.",
            "COPY에서는 맨 위 카드의 사본 한 장을 더 올립니다. READ에서는 위 카드의 수를 기록칸 R에 적습니다. 더미에 남은 모든 카드를 합산하지 마세요.",
            "각 장면의 더미를 아래에서 위 순으로 종이에 그려 보세요. 표식 번호는 수량으로 쓰이지 않습니다. 이 자료는 이미 정해진 여덟 장면을 보여 주는 정적 관찰표입니다.",
        ],
    )


def _read_trace(files):
    rows = read_csv(files["legend.csv"], ("mark", "action"), 4)
    key = dict(rows)
    check(
        set(key.values()) == set(ACTIONS)
        and all(re.fullmatch(r"[0-9]{2}", code) for code in key)
    )
    trace = read_csv(files["trace.csv"], ("step", "mark", "units"), 8)
    # Only a closed set of fixed, eight-row diagrams is valid.
    check(tuple(key[row[1]] for row in trace) in DIAGRAMS)
    check(_encode_trace(trace) == files["trace.bin"])
    stack = []
    for step, (index, code, value) in enumerate(trace, 1):
        check(index == str(step))
        check(
            re.fullmatch(r"[1-9][0-9]?", value) if key[code] == "CARD" else value == "-"
        )
        if key[code] == "CARD":
            stack.append(int(value))
        elif key[code] == "COPY":
            stack.append(stack[-1])
        elif key[code] == "JOIN":
            stack.append(stack.pop() + stack.pop())
        else:
            check(len(stack) == 1 and step == 8)
    return str(stack[-1])


STOCK = ("batch", "opening", "arrived", "issued", "remaining", "tally")


def _stock_case(rng):
    names = labels(rng, "LOT")
    records = []
    for i, batch in enumerate(names):
        opening, arrived, issued = (
            rng.randint(30, 54),
            rng.randint(8, 23),
            rng.randint(5, 28),
        )
        remaining = opening + arrived - issued + int(i in (1, 3))
        tally = (
            opening + 2 * arrived + 3 * issued + 4 * remaining + int(i in (2, 3))
        ) % 10
        records.append((batch, opening, arrived, issued, remaining, tally))
    rng.shuffle(records)
    ledger = []
    for batch, *fields in records:
        remainder = 0
        for field in fields[:4]:
            remainder = (7 * remainder + field) % 97
        ledger.append((batch, (remainder + int(batch == names[3])) % 97))
    rng.shuffle(ledger)
    return (
        {
            "stock.csv": csv_bytes(STOCK, records),
            "ledger.csv": csv_bytes(("batch", "remainder"), ledger),
        },
        names[0],
        names,
        "창고 재고표 stock.csv에서 재고 수지, 한 자리 검산값과 별도 장부의 나머지가 모두 일치하는 출고 묶음의 batch 이름을 찾으세요.",
        [
            "각 행은 독립된 묶음입니다. opening은 시작 재고, arrived는 입고량, issued는 출고량, remaining은 마감 재고, tally는 한 자리 검산값입니다.",
            "먼저 시작 재고와 입고량을 더한 뒤 출고량을 빼세요. 이 수가 표의 마감 재고와 같아야 합니다.",
            "다음에는 표에 기록된 네 수에 왼쪽부터 1, 2, 3, 4를 곱해 더하세요. 총합의 일의 자리가 tally와 같아야 합니다. 마감 재고를 임의로 정정한 뒤 계산하면 원래 기록의 오류를 놓칠 수 있습니다.",
            "별도 장부 ledger.csv의 remainder도 대조합니다. 0에서 시작해 앞의 네 수를 차례대로 읽습니다. 매번 직전 값에 7을 곱하고 이번 수를 더한 뒤 97로 나눈 나머지만 남깁니다.",
            "세 조건의 확인 결과를 별도 칸에 표시하세요. 이 검산은 기록 실수를 찾는 장치입니다. 작성자나 출처를 인증하지는 않습니다.",
        ],
    )


def _read_stock(files):
    records = read_csv(files["stock.csv"], STOCK, 4)
    ledger = dict(read_csv(files["ledger.csv"], ("batch", "remainder"), 4))
    check(set(ledger) == {r[0] for r in records})
    check(all(re.fullmatch("[0-9]{1,2}", x) for x in ledger.values()))
    accepted = []
    check(len({r[0] for r in records}) == 4)
    for batch, *cells in records:
        check(
            re.fullmatch("LOT-[0-9]{4}", batch)
            and all(re.fullmatch("[0-9]{1,2}", n) for n in cells)
        )
        opening, arrived, issued, balance, tally = map(int, cells)
        weighted = sum(i * int(n) for i, n in enumerate(cells[:4], 1))
        remainder = (343 * opening + 49 * arrived + 7 * issued + balance) % 97
        if (
            opening + arrived == issued + balance
            and weighted % 10 == tally
            and remainder == int(ledger[batch])
        ):
            accepted.append(batch)
    return unique(accepted)


SECTION_NAMES = ("DELTA", "ATLAS", "COVE", "PEAK", "SHOAL", "VALLEY", "BANK", "MESA")


def _section_case(rng):
    names = rng.sample(SECTION_NAMES, 4)
    order = rng.sample(names, 4)
    strings = bytearray()
    offsets = {}
    for name in order:
        offsets[name] = len(strings)
        strings.extend(name.encode() + b"\0")
    counts = sorted(rng.sample(range(11, 95), 4))
    rows = [
        (2, counts[2], names[0]),
        (2, counts[1], names[1]),
        (1, counts[3], names[2]),
        (3, counts[0], names[3]),
    ]
    rng.shuffle(rows)
    start = rng.choice((12, 14, 16))
    text = start + len(rows) * 6
    data = pack(
        "<4sBBHHH", b"TBL!", 1, len(rows), start, text, text + len(strings)
    ) + bytes(start - 12)
    data += b"".join(pack("<BBHH", kind, 0, offsets[name], n) for kind, n, name in rows)
    return (
        {"sections.bin": data + strings},
        names[0],
        names,
        "실행할 수 없는 모형 파일 sections.bin에서 종류가 2인 구역만 비교하세요. 항목 수가 더 많은 구역의 이름은 무엇인가요?",
        [
            "이 파일은 실제 실행 형식의 섹션 표와 문자열 표를 작은 도면으로 단순화한 자료입니다. TBL! 서명을 가진 자체 형식입니다. 16진수 보기에서 읽기만 하세요.",
            "오프셋은 0부터 셉니다. 모든 2바이트 수는 작은 자리부터 읽습니다. 예를 들어 20 00은 16진수 0020이며 십진수로 32입니다.",
            "첫 4바이트는 서명입니다. 4는 버전, 5는 구역 수입니다. 6~7은 구역 표의 시작, 8~9는 문자열 표의 시작, 10~11은 파일 전체 크기를 나타냅니다.",
            "구역 표의 한 행은 6바이트입니다. 첫 바이트는 종류, 둘째는 예약값 00입니다. 셋째와 넷째는 이름의 상대 위치이고 마지막 두 바이트는 항목 수입니다.",
            "선택한 행의 상대 위치를 문자열 표의 시작 위치에 더하세요. 그 지점에서 다음 00 바로 앞까지를 ASCII로 읽습니다. 구역 표의 행과 문자열의 순서가 같을 필요는 없습니다.",
        ],
    )


def _read_sections(files):
    data = files["sections.bin"]
    magic, version, count, start, text, size = unpack_from("<4sBBHHH", data)
    check((magic, version, count) == (b"TBL!", 1, 4))
    check(12 <= start and start + 6 * count == text < size == len(data))
    check(not any(data[12:start]) and data.endswith(b"\0"))
    strings = {}
    p = text
    while p < size:
        end = data.index(b"\0", p)
        check(len(strings) < count and re.fullmatch(rb"[A-Z]{1,12}", data[p:end]))
        strings[p - text] = data[p:end].decode()
        p = end + 1
    check(len(set(strings.values())) == count)
    selected = []
    for row in range(count):
        kind, reserved, offset, length = unpack_from("<BBHH", data, start + row * 6)
        check(kind in (1, 2, 3) and reserved == 0 and length)
        name = strings.pop(offset)
        if kind == 2:
            selected.append((length, name))
    check(len(selected) == 2 and selected[0][0] != selected[1][0])
    return max(selected)[1]


LESSONS = {
    "REV-01": (_state_case, _read_state),
    "REV-02": (_display_case, _read_display),
    "REV-03": (_trace_case, _read_trace),
    "REV-04": (_stock_case, _read_stock),
    "REV-05": (_section_case, _read_sections),
}
