"""Store, load and forget a user's LeetCode cookies — always encrypted in the database.
Plain cookie values only ever exist in memory, for the moment we use them."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.leetcode import Credentials
from app.core.crypto import decrypt, encrypt
from app.models import LeetCodeCredential


def save_credentials(db: Session, profile_id: int, creds: Credentials) -> None:
    row = db.scalar(select(LeetCodeCredential).where(LeetCodeCredential.profile_id == profile_id))
    if row is None:
        row = LeetCodeCredential(profile_id=profile_id)
        db.add(row)
    row.session_encrypted = encrypt(creds.session)
    row.csrf_encrypted = encrypt(creds.csrf_token)
    row.verified_at = datetime.now(UTC)
    row.expired = False
    db.commit()


def load_credentials(db: Session, profile_id: int) -> Credentials | None:
    """Working cookies for this profile, or None (not connected / expired / undecryptable)."""
    row = db.scalar(select(LeetCodeCredential).where(LeetCodeCredential.profile_id == profile_id))
    if row is None or row.expired:
        return None
    session, csrf = decrypt(row.session_encrypted), decrypt(row.csrf_encrypted)
    if session is None or csrf is None:
        return None
    return Credentials(session=session, csrf_token=csrf)


def mark_expired(db: Session, profile_id: int) -> None:
    row = db.scalar(select(LeetCodeCredential).where(LeetCodeCredential.profile_id == profile_id))
    if row is not None:
        row.expired = True
        db.commit()


def delete_credentials(db: Session, profile_id: int) -> bool:
    row = db.scalar(select(LeetCodeCredential).where(LeetCodeCredential.profile_id == profile_id))
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def credential_status(db: Session, profile_id: int) -> LeetCodeCredential | None:
    return db.scalar(select(LeetCodeCredential).where(LeetCodeCredential.profile_id == profile_id))
