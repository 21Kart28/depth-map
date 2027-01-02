"""Who is asking: guests, accounts, passwords and tokens. No route is defined here."""

import hashlib
import hmac
import math
import secrets
import unicodedata
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore

from pydantic import SecretStr

from depthmap.limits import RateLimiter
from depthmap.models import AccountRequest, Person, Session, SignInRequest
from depthmap.store import Repository
from depthmap.store_accounts import AccountStore

# scrypt's cost numbers. OWASP lists five sets of about equal strength; this one takes 16 MB, so
# HASHES_AT_ONCE of them fit next to the app on a 512 MB host
N, R, P = 2**14, 8, 5
HASHES_AT_ONCE = 4
SESSION_DAYS = 30
# sign-ins, new accounts and invite codes in ten minutes, from one address and from everyone.
# Several people can share one Wi-Fi
TRIES = 30
TRIES_TOTAL = 100
# wrong passwords for one username from one address. Counted for the username alone, a stranger
# could lock its owner out
WRONG_TRIES = 10

# the error name, its status and its text
REFUSALS = {
    "not_signed_in": (401, "this needs a valid token"),
    "wrong_username_or_password": (401, "wrong username or password"),
    "wrong_invite_code": (403, "wrong invite code"),
    "sharing_off": (403, "sharing between real accounts is not open yet"),
    "not_a_therapist": (403, "this needs a therapist's account"),
    "no_map": (403, "a therapist's account has no Map of its own"),
    "made_up": (403, "a made-up person cannot do this"),
    "wrong_invitation": (404, "this invitation is not open"),
    "name_needed": (403, "a guest cannot accept an invitation, it needs an account"),
    "no_replies": (403, "no model writes back to someone who has a therapist here"),
    "example_full": (409, "this example has taken all the answers it takes"),
    "theme_not_shared": (409, "a theme on this answer is not shared"),
    "not_shareable": (409, "this answer cannot be shared"),
    "has_answers": (409, "this browser already has answers"),
    "google_sign_in_failed": (400, "Google did not confirm this sign-in"),
    "wrong_password": (403, "wrong password"),
    "google_account_in_use": (409, "this Google account opens another account"),
    "only_way_in": (409, "this account has no password, so Google is the only way in"),
    "google_unavailable": (503, "Google could not be asked, try again in a minute"),
    "already_signed_in": (409, "this token already belongs to an account"),
    "username_taken": (409, "this username is taken"),
    "too_many_requests": (429, "too many tries, try again in 10 minutes"),
    "service_unavailable": (503, "too busy, try again in a minute"),
}


class Refused(Exception):
    """A request turned away with one of the names in REFUSALS."""

    def __init__(self, error: str):
        super().__init__(error)
        self.error = error
        self.status_code, self.detail = REFUSALS[error]


def scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # the same accented letter can be typed as one character or as two, depending on the keyboard
    text = unicodedata.normalize("NFKC", password).encode()
    return hashlib.scrypt(text, salt=salt, n=n, r=r, p=p)


def hash_password(password: str) -> str:
    # the numbers are kept with the hash, so raising them later does not lock anyone out
    salt = secrets.token_bytes(16)
    return f"{N}${R}${P}${salt.hex()}${scrypt(password, salt, N, R, P).hex()}"


def password_matches(password: str, stored: str) -> bool:
    n, r, p, salt, expected = stored.split("$")
    found = scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    return hmac.compare_digest(found, bytes.fromhex(expected))


def token_hash(token: str) -> str:
    # plain sha256 is enough: a token is 32 random bytes, so there is nothing to guess
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    """Makes guests and accounts, and finds the person behind a token."""

    def __init__(self, repo: Repository, invite_code: SecretStr | None):
        self._repo = repo
        self._store = AccountStore(repo)
        self._invite_code = invite_code
        self._hash_places = BoundedSemaphore(HASHES_AT_ONCE)
        self._by_address = RateLimiter(TRIES, TRIES_TOTAL)
        self._wrong_tries = RateLimiter(WRONG_TRIES, math.inf)

    def find(self, token: str | None) -> Person | None:
        return self._repo.find_person(token_hash(token), datetime.now(UTC)) if token else None

    def make_guest(self, smoke: bool) -> tuple[Person, str]:
        person = Person(id=self._new_id("smoke-" if smoke else ""))
        self._repo.add_person(person)
        return person, self._new_token(person)

    def count_try(self, address: str) -> None:
        """Take one place in the limit on guessing, for names, passwords and codes alike."""
        if not self._by_address.allow(address):
            raise Refused("too_many_requests")

    def make_account(
        self, request: AccountRequest, address: str, guest: Person | None
    ) -> tuple[Person, str]:
        """A new account, or the guest turned into one, with everything the guest wrote."""
        self.count_try(address)
        if guest and guest.username:
            raise Refused("already_signed_in")
        if guest and guest.made_up_name:
            raise Refused("made_up")
        # a therapist's account has no Map of its own, so the answers would be out of reach
        if request.therapist and guest and self._repo.count_entries(guest.id):
            raise Refused("has_answers")
        if request.invite_code and not self._is_invite_code(request.invite_code):
            raise Refused("wrong_invite_code")
        invited = bool(request.invite_code or (guest and guest.invited))
        person = (guest or Person(id=self._new_id())).model_copy(
            update={
                "username": request.username,
                "password_hash": self._with_a_place(hash_password, request.password),
                "invited": invited,
                "role": "therapist" if request.therapist else "client",
                "name": request.name,
            }
        )
        if not guest:
            self._repo.add_person(person)
        elif not self._repo.upgrade_guest(person):
            # another request with the same token got there first
            raise Refused("already_signed_in")
        return person, self._new_token(person)

    def invite(self, person: Person, code: str, address: str) -> Person:
        """The same guest or account, from now on with the provider in the settings."""
        self.count_try(address)
        if not self._is_invite_code(code):
            raise Refused("wrong_invite_code")
        self._repo.invite(person.id)
        return person.model_copy(update={"invited": True})

    def sign_in(self, request: SignInRequest, address: str) -> tuple[Person, str]:
        # names that do not exist are counted too, or the 429 would tell which ones do
        who = f"{address} {request.username}"
        if not (self._by_address.allow(address) and self._wrong_tries.allow(who)):
            raise Refused("too_many_requests")
        person = self._repo.find_account(request.username)
        # an unknown name, or one that only Google opens, is hashed against nothing, so it takes
        # as long as a wrong password
        stored = (person and person.password_hash) or f"{N}${R}${P}${'00' * 16}${'00' * 64}"
        right = self._with_a_place(password_matches, request.password, stored)
        if not (person and person.password_hash and right):
            raise Refused("wrong_username_or_password")
        self._wrong_tries.forget(who)
        return person, self._new_token(person)

    def has_google(self, person: Person) -> bool:
        return self._store.is_linked(person.id)

    def take_over_guest(self, person: Person, guest_token: str) -> bool:
        """Moves what someone wrote before signing in to their account, when they ask for it."""
        # nobody could open the answers there
        if person.role == "therapist":
            raise Refused("no_map")
        guest = self.find(guest_token)
        if not (person.username and guest and guest.is_guest):
            return False
        self._store.move_guest(guest.id, person.id)
        return True

    def sign_out(self, token: str) -> None:
        self._repo.delete_session(token_hash(token))

    def _with_a_place(self, work, *arguments):
        # no waiting line: threads that wait here would be missing for someone in danger
        if not self._hash_places.acquire(blocking=False):
            raise Refused("service_unavailable")
        try:
            return work(*arguments)
        finally:
            self._hash_places.release()

    def _is_invite_code(self, code: str) -> bool:
        if not self._invite_code:
            return False
        # what is typed in is stripped too, and a pasted setting can end in a line break
        right = self._invite_code.get_secret_value().strip()
        return hmac.compare_digest(code.encode(), right.encode())

    def _new_id(self, prefix: str = "") -> str:
        return prefix + secrets.token_hex(16)

    def _new_token(self, person: Person) -> str:
        token = secrets.token_urlsafe(32)
        # a guest has no way to sign in again, so an expired token would cost them their answers
        expires = datetime.now(UTC) + timedelta(days=SESSION_DAYS) if person.username else None
        self._repo.add_session(
            Session(token_hash=token_hash(token), person_id=person.id, expires_at=expires)
        )
        return token
