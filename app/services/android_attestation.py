"""Android KeyDescription decoding and pinned PKIX verification. No device-supplied trust anchors."""
import base64
import json
import os
import time
from pathlib import Path

from asn1crypto import core, parser
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from OpenSSL import crypto

OID = x509.ObjectIdentifier("1.3.6.1.4.1.11129.2.1.17")
PACKAGE = "com.smartattendance.employee"


def expected_package(app_env: str) -> str:
    """Choose the only valid package from the server environment."""
    suffix = {"development": ".dev", "dev": ".dev", "staging": ".staging", "stg": ".staging"}
    return PACKAGE + suffix.get(app_env.strip().lower(), "")


class TrustUnavailable(Exception):
    pass


class Rejected(Exception):
    pass


def _trust(settings):
    try:
        anchors = x509.load_pem_x509_certificates(Path(settings.apk_attestation_roots_file).read_bytes())
        store = crypto.X509Store()
        for anchor in anchors:
            store.add_cert(crypto.X509.from_cryptography(anchor))
        with Path(settings.apk_revocations_file).open("rb") as stream:
            age = time.time() - os.fstat(stream.fileno()).st_mtime
            entries = json.load(stream)["entries"]
        if (not anchors or not entries or not isinstance(entries, dict) or not 0 <= age <= settings.apk_revocations_max_age_seconds
                or any(key != format(int(key, 16), "x") for key in entries)):
            raise TrustUnavailable
        return store, entries
    except (OSError, ValueError, TypeError, KeyError, crypto.Error) as exc:
        raise TrustUnavailable from exc


def _verified_extension(chain, signature, nonce, settings):
    store, revoked = _trust(settings)
    certs = [crypto.X509.from_cryptography(x509.load_der_x509_certificate(
        base64.b64decode(value, validate=True))) for value in chain]
    path = crypto.X509StoreContext(store, certs[0], certs[1:]).get_verified_chain()
    # Walk the verified path from the pinned root. Never skip an earlier
    # attestation in favor of an extension added by a descendant.
    for index in reversed(range(len(path))):
        cert = path[index].to_cryptography()
        if format(cert.serial_number, "x") in revoked:
            raise Rejected("revoked_certificate")
        try:
            extension = cert.extensions.get_extension_for_oid(OID)
        except x509.ExtensionNotFound:
            continue
        if index != 0 or len(path) < 2:
            raise Rejected("unexpected_attestation_path")
        key = cert.public_key()
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise Rejected("unexpected_attestation_key")
        key.verify(base64.b64decode(signature, validate=True), nonce, ec.ECDSA(hashes.SHA256()))
        return extension.value.value
    raise Rejected("extension_missing")


def _members(data, tag=16):
    # Bound parsing to the fixed-depth Android schema. Skip unknown explicit
    # authorization tags without decoding their contents.
    kind, constructed, actual, _, rest, trailer = parser.parse(data, strict=True)
    if (kind, constructed, actual) != (0, 1, tag) or trailer:
        raise ValueError("unexpected container")
    fields = []
    while rest:
        if len(fields) >= 80:
            raise ValueError("too many fields")
        size = parser.peek(rest)
        fields.append(rest[:size])
        rest = rest[size:]
    return fields


def _authorizations(data):
    result = {}
    for field in _members(data):
        kind, constructed, tag, _, contents, trailer = parser.parse(field, strict=True)
        if kind != 2 or not constructed or trailer or tag in result:
            raise ValueError("invalid authorization")
        result[tag] = contents
    return result


def _enum(data):
    kind, constructed, tag, _, value, _ = parser.parse(data, strict=True)
    if (kind, constructed, tag) != (0, 0, 10) or len(value) != 1:
        raise ValueError("invalid enum")
    return value[0]


def _octets(data):
    return core.OctetString.load(data, strict=True).native


def _integer(data):
    return core.Integer.load(data, strict=True).native


def verify(chain, signature, nonce, settings):
    description = _verified_extension(chain, signature, nonce, settings)
    version, level, _, key_level, challenge, _, software, hardware = _members(description)
    if _octets(challenge) != nonce:
        raise Rejected("challenge_mismatch")
    if _enum(level) not in (1, 2) or _enum(key_level) not in (1, 2):
        raise Rejected("software_attestation")
    sw, hw = _authorizations(software), _authorizations(hardware)
    # KM_ORIGIN_GENERATED, KM_PURPOSE_SIGN and KM_ALGORITHM_EC.
    if (_integer(hw[702]) != 0 or {_integer(x) for x in _members(hw[1], 17)} != {2}
            or _integer(hw[2]) != 3 or 600 in hw or 600 in sw):
        raise Rejected("key_policy_mismatch")
    if 704 not in hw or 704 in sw:
        raise Rejected("verified_boot_missing")
    boot = _members(hw[704])
    if len(boot) not in (3, 4) or boot[1] != b"\x01\x01\xff" or _enum(boot[2]) != 0 or not _octets(boot[0]):
        raise Rejected("boot_unverified")
    if _integer(version) < 2 or (709 in sw) == (709 in hw):
        raise Rejected("app_identity_unavailable")
    packages, digests = _members(_octets(sw[709] if 709 in sw else hw[709]))
    package, = _members(packages, 17)
    name, code = _members(package)
    if _octets(name) != expected_package(settings.app_env).encode():
        raise Rejected("package_mismatch")
    return _integer(code), {_octets(digest).hex() for digest in _members(digests, 17)}
