"""Portal state and transactional publication for the twenty local exercises."""

import hmac
import json
import math
import re
import sqlite3
from http.client import HTTPConnection, HTTPException
from time import time as clock

from . import artifact_store as store
from .artifact_store import FoundryError
from .database import connection, db_path, init_db
from .token_factory import derive_token, token_hash, validate_seed, verify_token

TRACKS = ("WEB", "FORENSICS", "REVERSING", "CRYPTO")
CARD = (
    "id",
    "title",
    "track",
    "security_domain",
    "tier",
    "summary",
    "artifact_filename",
    "sandbox_route",
)
CATALOG = (*CARD, "concept_guide")
JOINED = """
    SELECT c.*, p.completed, p.guidance_viewed
    FROM challenges c JOIN learner_progress p ON p.challenge_id=c.id
    WHERE c.active=1
"""
DIGEST = re.compile(r"[0-9a-f]{64}")


def _digest_format(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def _seed(db):
    row = db.execute("SELECT seed FROM factory_state WHERE id=1").fetchone()
    return row[0] if row else None


def current_seed() -> int | None:
    if not db_path().exists():
        return None
    with connection() as db:
        return _seed(db)


def _challenge(db, challenge_id):
    row = db.execute(JOINED + " AND c.id=?", (challenge_id,)).fetchone()
    if not row:
        raise FoundryError(
            "등록된 문제를 찾을 수 없습니다.", "CHALLENGE_NOT_FOUND", 404
        )
    return row


def _card(row):
    return {
        **{key: row[key] for key in CARD},
        "completed": bool(row["completed"]),
        "guidance_viewed": bool(row["guidance_viewed"]),
    }


def challenges(track=None):
    sql, args = JOINED, ()
    if track:
        sql += " AND c.track=?"
        args = (track,)
    with connection() as db:
        return [
            _card(row) for row in db.execute(sql + " ORDER BY c.display_order", args)
        ]


def _verified_archive(row):
    path = store.artifact_path(
        store.root_directory(), row["id"], row["artifact_filename"]
    )
    data = store.read_file(path)
    if store.digest(data) != row["artifact_sha256"]:
        raise FoundryError(
            "빌드 후 파일이 변경되었습니다. 원본을 별도 보관하고 다시 빌드하세요."
        )
    return data


def download(challenge_id):
    # A writer reservation serializes reads of external ZIPs with rebuilds in
    # both the CLI and the portal. Return these exact bytes, never a path to reopen.
    with connection(write=True) as db:
        row = _challenge(db, challenge_id)
        return row["artifact_filename"], _verified_archive(row)


def detail(challenge_id):
    with connection(write=True) as db:
        row = _challenge(db, challenge_id)
        task = store.public_exercise(store.read_exercise(_verified_archive(row)))
        db.execute(
            "UPDATE learner_progress SET guidance_viewed=1 WHERE challenge_id=?",
            (challenge_id,),
        )
        card = _card(row)
        card["guidance_viewed"] = True
        return {
            "challenge": card,
            "concept_guide": row["concept_guide"],
            "exercise": task,
        }


def progress():
    with connection() as db:
        counts = dict.fromkeys(TRACKS, 0)
        total = 0
        for row in db.execute("""
            SELECT c.track, count(*), sum(p.completed)
            FROM challenges c JOIN learner_progress p ON c.id=p.challenge_id
            WHERE c.active=1 GROUP BY c.track
        """):
            counts[row[0]] = row[2]
            total += row[1]
        return {
            "seed": _seed(db),
            "total": total,
            "completed": sum(counts.values()),
            "by_track": counts,
        }


def _check_rate(db):
    now = clock()
    db.execute("DELETE FROM submission_window WHERE accepted_at<=?", (now - 60,))
    count, earliest = db.execute(
        "SELECT COUNT(*),MIN(accepted_at) FROM submission_window"
    ).fetchone()
    if count >= 60:
        delay = max(1, math.ceil(earliest + 60 - now))
        raise FoundryError(
            f"{delay}초 후에 다시 제출하세요.", "RATE_LIMIT", 429, retry_after=delay
        )
    db.execute("INSERT INTO submission_window(accepted_at) VALUES(?)", (now,))


def submit(challenge_id: str, token: str | None = None, *, label: str | None = None):
    with connection(write=True) as db:
        row = _challenge(db, challenge_id)
        _check_rate(db)
        if label is not None:
            task = store.read_exercise(_verified_archive(row))
            token = next(
                (c["token"] for c in task["choices"] if c["label"] == label), None
            )
            if token is None:
                raise FoundryError(
                    "현재 문제의 선택지를 확인하세요.", "INVALID_CHOICE", 422
                )
        if not isinstance(token, str) or not token.strip() or len(token) > 256:
            raise FoundryError("토큰을 확인하세요.", "INVALID_SUBMISSION", 422)
        if not _digest_format(row["token_hash"]):
            raise FoundryError("문제의 검증 정보를 확인하세요.", "INVALID_DIGEST")
        correct = verify_token(token, row["token_hash"])
        db.execute(
            "INSERT INTO submissions(challenge_id,submitted_hash,is_correct) VALUES(?,?,?)",
            (challenge_id, token_hash(token), correct),
        )
        if correct:
            db.execute(
                """
                UPDATE learner_progress SET completed=1, completed_at=datetime('now')
                WHERE challenge_id=? AND completed=0
            """,
                (challenge_id,),
            )
    return {"challenge_id": challenge_id, "accepted": correct, "message": "checked"}


def _clear(db):
    db.execute("DELETE FROM submissions")
    return db.execute("""
        UPDATE learner_progress SET completed=0, guidance_viewed=0, completed_at=NULL
    """).rowcount


def reset_progress():
    with connection(write=True) as db:
        return {"reset": _clear(db)}


def _valid_digest(row, seed):
    stored = row["token_hash"]
    return _digest_format(stored) and hmac.compare_digest(
        stored, token_hash(derive_token(seed, row["id"]))
    )


def _plan(db, items, seed):
    if len(items) != len(store.IDS) or {item["id"] for item in items} != store.IDS:
        raise FoundryError("20개 실습의 등록 정보를 확인하세요.", "INVALID_MANIFEST")
    root = store.root_directory(create=True)
    previous = {row["id"]: row for row in db.execute("SELECT * FROM challenges")}
    changes = []
    for item in items:
        cid = item["id"]
        path = store.artifact_path(root, cid, item["artifact_filename"])
        data = item["content"]
        task = store.read_exercise(data)
        if (
            not _valid_digest(item, seed)
            or sum(
                verify_token(option["token"], item["token_hash"])
                for option in task["choices"]
            )
            != 1
        ):
            raise FoundryError(
                "문제와 선택지의 검증 정보가 다릅니다.", "INVALID_MANIFEST"
            )
        old = store.read_file(path) if path.exists() else None
        if old == data:
            continue
        if old is not None:
            known = previous.get(cid)
            if (
                not known
                or known["artifact_filename"] != path.name
                or store.digest(old) != known["artifact_sha256"]
            ):
                raise FoundryError(
                    "기존 파일을 보존했습니다. 다른 폴더로 옮기고 다시 빌드하세요.",
                    "ARTIFACT_CONFLICT",
                )
        changes.append(store.Change(path, old, data))
    return changes


def rebuild(seed: int):
    from .artifact_builder import build_all

    try:
        validate_seed(seed)
    except ValueError as exc:
        raise FoundryError(str(exc), "INVALID_SEED", 422) from exc
    try:
        items = build_all(seed)
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise FoundryError(
            "실습 목록과 빌드 자료를 확인하세요.", "BUILD_FAILED", 503
        ) from exc
    init_db()
    with connection(write=True) as db:
        changes = _plan(db, items, seed)
        if _seed(db) != seed:
            _clear(db)
        db.execute("UPDATE challenges SET active=0")
        for rank, item in enumerate(items):
            values = {key: item[key] for key in (*CATALOG, "token_hash")}
            db.execute(
                """
                INSERT INTO challenges(id,title,track,security_domain,tier,summary,artifact_filename,
                                       sandbox_route,concept_guide,token_hash,display_order,artifact_sha256)
                VALUES(:id,:title,:track,:security_domain,:tier,:summary,:artifact_filename,
                       :sandbox_route,:concept_guide,:token_hash,:display_order,:artifact_sha256)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title, track=excluded.track, security_domain=excluded.security_domain,
                    tier=excluded.tier, summary=excluded.summary, artifact_filename=excluded.artifact_filename,
                    sandbox_route=excluded.sandbox_route, concept_guide=excluded.concept_guide,
                    token_hash=excluded.token_hash, display_order=excluded.display_order,
                    artifact_sha256=excluded.artifact_sha256, active=1
            """,
                {
                    **values,
                    "display_order": rank,
                    "artifact_sha256": store.digest(item["content"]),
                },
            )
            db.execute(
                "INSERT OR IGNORE INTO learner_progress(challenge_id) VALUES(?)",
                (item["id"],),
            )
        db.execute(
            "INSERT INTO factory_state(id,seed) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET seed=excluded.seed",
            (seed,),
        )
        # A failed SQLite commit is inside the restoration boundary.
        with store.publish(changes):
            db.commit()
    return {"rebuilt": len(items), "seed": seed}


def verify_integrity():
    from .artifact_builder import catalog
    from .solver import solve_package

    status = {
        "ok": False,
        "database_ok": False,
        "artifacts_ok": False,
        "challenges_loaded": 0,
        "artifacts_checked": 0,
        "invalid_ids": sorted(store.IDS),
        "seed": None,
    }
    if not db_path().is_file():
        return status
    try:
        with connection(write=True) as db:
            seed = status["seed"] = _seed(db)
            # A missing progress row is a database fault. The corresponding
            # ZIP still has to be checked and included in the file count.
            rows = list(
                db.execute("""
                SELECT c.*, p.challenge_id IS NOT NULL AS has_progress
                FROM challenges c LEFT JOIN learner_progress p ON p.challenge_id=c.id
                WHERE c.active=1 ORDER BY c.display_order
            """)
            )
            status["challenges_loaded"] = len(rows)
            broken = store.IDS - {row["id"] for row in rows}
            invalid = set(broken)
            valid_db = (
                db.execute("PRAGMA integrity_check").fetchall()[0][0] == "ok"
                and not db.execute("PRAGMA foreign_key_check").fetchall()
                and seed is not None
                and len(rows) == len(store.IDS)
                and not invalid
            )
            metadata = {item["id"]: item for item in catalog()}
            valid_files = not invalid
            for row in rows:
                cid = row["id"]
                if (
                    cid not in metadata
                    or seed is None
                    or not row["has_progress"]
                    or not _digest_format(row["token_hash"])
                    or not _digest_format(row["artifact_sha256"])
                    or any(row[key] != metadata[cid][key] for key in CATALOG)
                ):
                    invalid.add(cid)
                    valid_db = False
                try:
                    data = _verified_archive(row)
                    store.read_exercise(data)
                    answer = solve_package(data, cid)
                    status["artifacts_checked"] += 1
                except (OSError, ValueError):
                    valid_files = False
                    invalid.add(cid)
                    continue
                if _digest_format(row["token_hash"]) and not verify_token(
                    answer["token"], row["token_hash"]
                ):
                    valid_db = False
                    invalid.add(cid)
            status.update(
                ok=valid_db and valid_files,
                database_ok=valid_db,
                artifacts_ok=valid_files,
                invalid_ids=sorted(invalid),
            )
    except (sqlite3.DatabaseError, OSError, ValueError):
        return status
    return status


def sandbox_reachable():
    # Raw HTTPConnection uses exactly the loopback endpoint and never follows
    # redirects or resolves environment proxy settings.
    conn = HTTPConnection("127.0.0.1", 8108, timeout=0.5)
    try:
        conn.request("GET", "/api/health", headers={"Connection": "close"})
        response = conn.getresponse()
        if response.status != 200:
            return False
        body = response.read(4097)
        if len(body) > 4096:
            return False
        data = json.loads(body.decode("utf-8"))
        return isinstance(data, dict) and data.get("status") == "ok"
    except (OSError, HTTPException, ValueError, RecursionError):
        return False
    finally:
        conn.close()


def health():
    with connection() as db:
        count = db.execute("SELECT COUNT(*) FROM challenges WHERE active=1").fetchone()[
            0
        ]
    return {
        "status": "ok",
        "challenges_loaded": count,
        "sandbox_reachable": sandbox_reachable(),
    }
