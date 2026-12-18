"""Legacy policy lifecycle: validate → (atomic) activate → version history → freeze."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.database import models as m
from app.exceptions import PolicyFrozen
from app.policy_language.compiler.compiler import CompiledPolicy, compile_policy
from app.services import authorization_service as authz
from app.services.common import audit


def registered_handles(db: Session, owner_id: str) -> list[str]:
    return [b.handle for b in db.query(m.Beneficiary).filter_by(owner_id=owner_id, status="active").all()]


def validate(db: Session, owner: m.Owner, source: str) -> CompiledPolicy:
    """Lex, parse, interpret and compile. Raises PolicySyntaxError; stores nothing."""
    return compile_policy(source, registered_handles(db, owner.id))


def preview_dict(cp: CompiledPolicy, diagnostics: list | None = None) -> dict:
    return {
        "valid": True,
        "statements": cp.ir.summary(),
        "ast": cp.program.to_dict(),
        "prolog_facts": cp.facts,
        "warnings": list(cp.ir.warnings),
        "diagnostics": [d.to_dict() for d in (diagnostics or [])],
        "tokens": _tokens(cp.source),
        "source_hash": cp.source_hash,
    }


def _tokens(source: str) -> list[dict]:
    """The lexer's output, for the compiler-pipeline view (NEWLINE/INDENT/DEDENT included)."""
    from app.policy_language.lexer.lexer import tokenize
    return [{"type": t.type.value if hasattr(t.type, "value") else str(t.type), "value": t.value,
             "line": t.line, "column": t.column} for t in tokenize(source)]


def analyze(db: Session, owner: m.Owner, cp: CompiledPolicy, today) -> list:
    """Static analysis pass (W001-W005, I001) over the parsed program."""
    from app.policy_language.analysis import analyze as run
    return run(cp.program, registered_handles(db, owner.id), today)


def _program(db: Session, owner_id: str) -> m.PolicyProgram:
    prog = db.query(m.PolicyProgram).filter_by(owner_id=owner_id).one_or_none()
    if prog is None:
        prog = m.PolicyProgram(owner_id=owner_id)
        db.add(prog)
        db.flush()
    return prog


def activate(db: Session, owner: m.Owner, actor: m.User, source: str) -> m.PolicyVersion:
    """Compile and activate atomically. Either every row of the new version is
    written and the previous version superseded, or nothing changes."""
    if owner.status == "deceased":
        audit(db, "policy.change_rejected", owner_id=owner.id, actor=actor, outcome="deny", reason="frozen")
        db.commit()
        raise PolicyFrozen("owner deceased")
    if not authz.may_modify_policy(db, owner):  # Prolog decides (also fails closed)
        audit(db, "policy.change_rejected", owner_id=owner.id, actor=actor, outcome="deny", reason="prolog")
        db.commit()
        raise PolicyFrozen("prolog denied policy modification")

    compiled = validate(db, owner, source)  # raises before anything is written

    try:
        prog = _program(db, owner.id)
        current = (db.query(m.PolicyVersion).filter_by(program_id=prog.id, status="active").all())
        next_version = (db.query(m.PolicyVersion).filter_by(program_id=prog.id).count()) + 1
        for v in current:
            v.status = "superseded"
        version = m.PolicyVersion(
            program_id=prog.id, version=next_version, source=compiled.source,
            source_hash=compiled.source_hash, ast_json=compiled.program.to_dict(),
            compiled_facts=compiled.facts, status="active", frozen=False, created_by=actor.id,
        )
        db.add(version)
        db.flush()
        for proto in compiled.ir.protocols:
            row = m.ProtocolRow(policy_version_id=version.id, beneficiary_handle=proto.beneficiary)
            db.add(row)
            db.flush()
            for g in proto.grants:
                db.add(m.PermissionGrant(protocol_id=row.id, level=g.level, selector=g.selector.to_prolog(),
                                         description=g.describe()))
            for d in proto.denials:
                db.add(m.ExplicitDenial(protocol_id=row.id, level=d.level, selector=d.selector.to_prolog(),
                                        description=d.describe()))
        for r in compiled.ir.releases:
            db.add(m.LetterRelease(policy_version_id=version.id, title=r.title,
                                   beneficiary_handle=r.beneficiary, release_date=r.release_date))
        if compiled.ir.custody:
            db.add(m.CustodyRule(policy_version_id=version.id, successor_handle=compiled.ir.custody.successor,
                                 days=compiled.ir.custody.days))
        if compiled.ir.default_writing_mode:
            owner.default_writing_mode = compiled.ir.default_writing_mode
        audit(db, "policy.activated", owner_id=owner.id, actor=actor, outcome="allow",
              version=next_version, source_hash=compiled.source_hash)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return version


def versions(db: Session, owner_id: str) -> list[m.PolicyVersion]:
    prog = db.query(m.PolicyProgram).filter_by(owner_id=owner_id).one_or_none()
    if not prog:
        return []
    return db.query(m.PolicyVersion).filter_by(program_id=prog.id).order_by(m.PolicyVersion.version.desc()).all()


def trigger_death(db: Session, owner: m.Owner, actor: m.User) -> m.PolicyVersion | None:
    """Controlled simulation of the death trigger. Freezes the active policy."""
    if owner.status == "deceased":
        return authz.active_policy(db, owner.id)
    owner.status = "deceased"
    owner.death_triggered_at = datetime.now(timezone.utc)
    policy = authz.active_policy(db, owner.id)
    if policy:
        policy.frozen = True
    audit(db, "owner.death_trigger", owner_id=owner.id, actor=actor, outcome="info",
          frozen_version=policy.version if policy else None,
          frozen_source_hash=policy.source_hash if policy else None, simulation=True)
    db.commit()
    return policy
