"""Finite, stateless classroom simulations. No interpreter, external I/O or real identities."""

import json
import posixpath
import sqlite3
from contextlib import closing
from html import escape
from pathlib import PurePosixPath


def _orders(data):
    # This table is private to this call. The only query has one bound data value.
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE orders(code TEXT PRIMARY KEY, item TEXT NOT NULL)")
        db.executemany("INSERT INTO orders VALUES (?, ?)", data["rows"])
        db.execute("PRAGMA query_only=ON")
        result = db.execute(
            "SELECT code FROM orders WHERE item = ?", (data["search"],)
        ).fetchall()
        if len(result) != 1:
            raise ValueError("한 개의 주문이 필요합니다.")
        return result[0][0]


def _owner(data):
    allowed = [
        name for name, owner in data["documents"] if owner == data["session_owner"]
    ]
    if len(allowed) != 1:
        raise ValueError("소유자를 확인하세요.")
    return allowed[0]


def _validation(data):
    # These are decisions returned by a trusted verifier, never token claims.
    items = [
        item["id"]
        for item in data["reports"]
        if item["profile"] == data["required_profile"]
        and item["signature_checked"] is True
        and item["in_time"] is True
    ]
    if len(items) != 1:
        raise ValueError("검증 보고서를 확인하세요.")
    return items[0]


def _render(data):
    return "<em>" + escape(data["display_name"], quote=True) + "</em>"


def _virtual(data):
    root = PurePosixPath("/library")
    documents = {"/library/notes/moon.txt": "초승달", "/library/notes/sun.txt": "노을"}
    entry = PurePosixPath(posixpath.normpath(data["virtual_path"]))
    if entry.is_relative_to(root) and str(entry) in documents:
        return documents[str(entry)]
    return "조회 거부"


LABS = {
    "WEB-01": (
        "파라미터 바인딩 경계",
        "주문표에서 품목명 O'Neil과 완전히 일치하는 주문을 조회합니다. P17은 Ocean, P21은 O'Neil, P24는 Neil입니다. 고정 질의의 매개변수로 품목명을 보냈을 때 반환되는 번호를 고르세요.",
        {
            "rows": [["P17", "Ocean"], ["P21", "O'Neil"], ["P24", "Neil"]],
            "search": "O'Neil",
        },
        ("P17", "P21", "P24", "조회 결과 없음"),
        _orders,
        "작은따옴표도 품목명의 일부입니다. 고정한 SQL에 검색어를 매개변수로 전달했기 때문에 값 전체를 비교합니다.",
    ),
    "WEB-02": (
        "객체 참조 인가 분리",
        "세션 소유자는 팀 B입니다. 별은 팀 C, 달은 팀 A, 바다는 팀 B가 소유합니다. 서버가 소유권을 확인한 뒤 열 수 있는 문서를 고르세요.",
        {"documents": [["별", "C"], ["달", "A"], ["바다", "B"]], "session_owner": "B"},
        ("별", "달", "바다", "모든 문서"),
        _owner,
        "요청한 문서의 소유 팀을 서버가 확인한 세션의 팀과 비교합니다. 문서 번호를 아는 것만으로 권한이 생기지는 않습니다.",
    ),
    "WEB-03": (
        "서명 토큰 검증 일관성",
        "서버의 지정 프로필은 P1입니다. 검증기가 보낸 (프로필, 서명 확인, 기한 내) 기록은 A(P1, 예, 예), B(P2, 예, 예), C(P1, 예, 아니요), D(P1, 아니요, 예)입니다. 세 조건을 모두 만족한 기록을 고르세요.",
        {
            "required_profile": "P1",
            "reports": [
                {
                    "id": i,
                    "profile": profile,
                    "signature_checked": ok,
                    "in_time": timely,
                }
                for i, profile, ok, timely in [
                    ("A", "P1", True, True),
                    ("B", "P2", True, True),
                    ("C", "P1", True, False),
                    ("D", "P1", False, True),
                ]
            ],
        },
        ("A", "B", "C", "D"),
        _validation,
        "검증 프로필은 서버의 허용 목록에서 정합니다. 신뢰하는 검증기의 서명 판정과 시간 조건도 모두 확인합니다.",
    ),
    "WEB-04": (
        "템플릿 표현식 격리",
        "이름은 Sea & Sky입니다. 고정된 em 태그 안에서 이름만 한 번 이스케이프하면 반환되는 HTML 원문을 고르세요.",
        {"display_name": "Sea & Sky"},
        (
            "Sea & Sky",
            "<em>Sea & Sky</em>",
            "<em>Sea &amp;amp; Sky</em>",
            "<em>Sea &amp; Sky</em>",
        ),
        _render,
        "이름의 &는 텍스트로 이스케이프합니다. 미리 정한 태그는 유지되고 이름은 템플릿 명령으로 해석되지 않습니다.",
    ),
    "WEB-05": (
        "경로 정규화 및 화이트리스트",
        "가상 문서함에 /library/notes/moon.txt(초승달)와 /library/notes/sun.txt(노을)가 등록돼 있습니다. /library//notes/./moon.txt를 정규화하고 /library 내부와 등록 목록을 확인한 결과를 고르세요.",
        {"virtual_path": "/library//notes/./moon.txt"},
        ("조회 거부", "초승달", "노을", "두 문서"),
        _virtual,
        "가상 경로에서 중복 구분자와 현재 폴더 표기를 정리합니다. 루트 안에 있는지, 등록된 키와 일치하는지를 차례로 확인합니다.",
    ),
}


def exercise(cid):
    title, prompt, _, choices, *_ = LABS[cid]
    return {
        "id": cid,
        "title": title,
        "prompt": prompt,
        "choices": [
            {"id": chr(65 + i), "label": label} for i, label in enumerate(choices)
        ],
    }


def observe(cid, choice_id):
    _, _, data, options, model, guide = LABS[cid]
    selected = options["ABCD".index(choice_id)]
    result = model(data)
    passed = result == selected
    return {
        "correct": passed,
        "result": result if passed else "",
        "feedback": guide if passed else "조건을 다시 대조하세요. " + guide,
    }


def generate(cid, rng):
    _, prompt, data, choices, model, _ = LABS[cid]
    result = model(data)
    contents = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    return (
        {"observations.json": contents},
        result,
        [v for v in choices if v != result],
        prompt,
    )


def solve(cid, files):
    _, _, model_data, _, function, _ = LABS[cid]
    provided = json.loads(files["observations.json"].decode("utf-8"))
    if provided != model_data:
        raise ValueError("실습 기록과 모형이 일치하지 않습니다.")
    return function(provided)
