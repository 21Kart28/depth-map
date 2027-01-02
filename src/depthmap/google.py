"""Sign in with Google: trades the code the page brings back for one scrambled number."""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from threading import BoundedSemaphore

import httpx
from pydantic import SecretStr

from depthmap.accounts import Accounts, Refused, password_matches, token_hash
from depthmap.models import Person
from depthmap.store import NameTaken
from depthmap.store_accounts import GoogleInUse

logger = logging.getLogger(__name__)

TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
# a call to Google holds a thread, and the crisis lines must always find one free
CALLS_AT_ONCE = 4
SECONDS = 10
# what Google can have against the settings. Only these words go to the log, never its own text
SETTING_ERRORS = (
    "invalid_client",
    "invalid_request",
    "invalid_scope",
    "redirect_uri_mismatch",
    "unauthorized_client",
    "unsupported_grant_type",
)


def challenge(verifier: str) -> str:
    """What the page sent to Google in place of the verifier: PKCE's S256, and the nonce too."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def read_claims(id_token: str) -> dict:
    # the signature is not checked. Google says that is fine for a token that came straight from
    # its token address over TLS, in reply to the client secret, and the keys to check it with
    # would come the same way. Never use this on a token that someone sent in
    part = id_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    if not isinstance(claims, dict):
        raise ValueError("not an id token")
    return claims


class Google:
    """The one call to Google, and the checks on what comes back."""

    def __init__(
        self,
        client_id: str,
        client_secret: SecretStr,
        id_key: SecretStr,
        page: str,
        transport: httpx.BaseTransport | None = None,
    ):
        # a pasted setting can end in a line break
        self._client_id = client_id.strip()
        self._client_secret = client_secret
        self._id_key = id_key.get_secret_value().strip().encode()
        # where Google sends the person back to. From the settings and never from the request
        self._redirect_uri = page + "/"
        self._http = httpx.Client(timeout=SECONDS, transport=transport)
        self._places = BoundedSemaphore(CALLS_AT_ONCE)
        self.key_check = self._scramble("key check")

    def _scramble(self, text: str) -> str:
        return hmac.new(self._id_key, text.encode(), hashlib.sha256).hexdigest()

    def person_key(self, code: str, verifier: str) -> str:
        """The stored form of who signed in. The number itself opens that person's reviews on
        Google Maps, so a copy of the table must not hold it."""
        claims = self._claims(code, verifier)
        sub, expires = claims.get("sub"), claims.get("exp")
        wrong = [
            name
            for name, right in {
                "iss": claims.get("iss") in ISSUERS,
                "aud": claims.get("aud") == self._client_id,
                # who asked for the token, when Google names them
                "azp": claims.get("azp", self._client_id) == self._client_id,
                "exp": isinstance(expires, int | float) and expires > time.time(),
                # also turns away a code that someone else's browser asked for
                "nonce": claims.get("nonce") == challenge(verifier),
                "sub": isinstance(sub, str) and sub != "",
            }.items()
            if not right
        ]
        if wrong:
            logger.warning("a token from Google was refused: %s", ", ".join(wrong))
            raise Refused("google_sign_in_failed")
        return self._scramble(sub)

    def _claims(self, code: str, verifier: str) -> dict:
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "client_id": self._client_id,
            "client_secret": self._client_secret.get_secret_value().strip(),
            "redirect_uri": self._redirect_uri,
        }
        if not self._places.acquire(blocking=False):
            raise Refused("google_unavailable")
        try:
            reply = self._http.post(TOKEN_URL, data=form)
            body = reply.json()
            if reply.status_code == 200:
                return read_claims(body["id_token"])
            error = body.get("error")
        except (httpx.HTTPError, ValueError, LookupError, AttributeError, TypeError) as failure:
            # only the type: the text of an error can quote the reply
            logger.warning("Google did not answer as expected: %s", type(failure).__name__)
            raise Refused("google_unavailable") from None
        finally:
            self._places.release()
        # an old, used or stolen code. Anything else is a wrong setting or trouble at Google
        if error == "invalid_grant":
            raise Refused("google_sign_in_failed")
        name = error if error in SETTING_ERRORS else "an error that is not in the list"
        logger.error("Google refused a sign-in with status %d: %s", reply.status_code, name)
        raise Refused("google_unavailable")


class GoogleAccounts(Accounts):
    """Accounts that can also be opened with a Google account."""

    def __init__(self, repo, invite_code: SecretStr | None, google: Google):
        super().__init__(repo, invite_code)
        self._google = google
        self._id_key_fits = False

    def google_sign_in(
        self, code: str, verifier: str, address: str, visitor: Person | None
    ) -> tuple[Person, str]:
        self.count_try(address)
        if visitor and visitor.made_up_name:
            raise Refused("made_up")
        key = self._ask(code, verifier)
        person = self._store.find(key)
        if not person:
            # an account that wants to add Google does it in the settings, with its password
            if visitor and visitor.username:
                raise Refused("already_signed_in")
            person = self._first_time(key, visitor)
        return person, self._new_token(person)

    def _ask(self, code: str, verifier: str) -> str:
        # with a changed key nobody's account would be found, and each of them would get an empty
        # one. So nobody gets in through Google until the old key is back
        if not self._id_key_fits:
            if self._store.has_other_id_key(self._google.key_check):
                logger.error("DEPTHMAP_GOOGLE_ID_KEY was changed, so Google sign-in is off")
                raise Refused("google_unavailable")
            self._id_key_fits = True
        return self._google.person_key(code, verifier)

    def _first_time(self, key: str, guest: Person | None) -> Person:
        # a made-up name, so that everything that tells accounts from guests by the name stays right
        name = f"google-{secrets.token_hex(6)}"
        person = (guest or Person(id=self._new_id())).model_copy(update={"username": name})
        is_guest = guest is not None
        try:
            added = self._store.add_person(person, key, self._google.key_check, is_guest)
        except NameTaken:
            # never the account that has the name
            raise Refused("service_unavailable") from None
        except GoogleInUse:
            added = False
        # a second tab can have got there first
        found = person if added else self._store.find(key)
        if not found:
            raise Refused("already_signed_in")
        return found

    def add_google(
        self, code: str, verifier: str, address: str, person: Person, password: str
    ) -> None:
        """Lets an account with a password be opened with Google too."""
        # the password again: an open page or a stolen token must not become a way in that lasts
        who = f"{address} {person.username}"
        if not (self._by_address.allow(address) and self._wrong_tries.allow(who)):
            raise Refused("too_many_requests")
        # before the call to Google, which uses up the code: a typing mistake can be tried again
        if not (
            person.password_hash
            and self._with_a_place(password_matches, password, person.password_hash)
        ):
            # not a 401, which tells the page that its token is no good
            raise Refused("wrong_password")
        self._wrong_tries.forget(who)
        key = self._ask(code, verifier)
        try:
            self._store.link(person.id, key, self._google.key_check)
        except GoogleInUse:
            raise Refused("google_account_in_use") from None

    def remove_google(self, person: Person, token: str) -> None:
        if not self._store.unlink(person.id, token_hash(token)):
            raise Refused("only_way_in")
