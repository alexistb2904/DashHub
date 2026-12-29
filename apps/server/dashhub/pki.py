"""The certificates of a DashHub server and of the PCs linked to it, made with the `cryptography` library.

The server keeps its own small certificate authority. It signs the server's TLS certificate and the certificate of
each PC it pairs. A PC pins the authority's fingerprint at pairing time, then both sides check each other on every
connection with plain TLS (mutual authentication). The PC's private key never leaves the PC: it sends a signing
request and gets back a certificate."""

import datetime
import hashlib
import ipaddress
import os
import socket
import ssl
from pathlib import Path

CA_DAYS = 3650 * 2
LEAF_DAYS = 825
CLIENT_DAYS = 3650


def _x509():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    return x509, hashes, serialization, ec, ExtendedKeyUsageOID, NameOID


def fingerprint(der):
    return hashlib.sha256(der).hexdigest()


def pem_fingerprint(pem):
    return fingerprint(ssl.PEM_cert_to_DER_cert(pem if isinstance(pem, str) else pem.decode()))


def _write_private(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)
    tmp.replace(path)


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def new_key():
    _, _, serialization, ec, _, _ = _x509()
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return key, pem


def load_key(pem):
    _, _, serialization, _, _, _ = _x509()
    return serialization.load_pem_private_key(pem, password=None)


def local_names(extra=()):
    names, ips = set(), set()
    host = socket.gethostname().lower()
    if host:
        short = host.split(".")[0]
        names |= {host, short, f"{short}.local", f"{short}.lan", f"{short}.home.arpa"}
    try:
        import psutil

        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and not a.address.startswith("169.254."):
                    ips.add(a.address)
    except Exception:
        pass
    ips |= {"127.0.0.1"}
    names.add("localhost")
    for value in extra:
        value = str(value).strip().lower()
        if not value:
            continue
        try:
            ipaddress.ip_address(value)
            ips.add(value)
        except ValueError:
            names.add(value)
    return sorted(names), sorted(ips)


class Authority:
    def __init__(self, folder: Path, extra_names=()):
        self.folder = Path(folder)
        self.extra_names = tuple(extra_names)
        self.ca_cert = self.folder / "ca.crt"
        self.ca_key = self.folder / "ca.key"
        self.cert = self.folder / "server.crt"
        self.key = self.folder / "server.key"

    def ensure(self):
        x509, hashes, serialization, _, _, NameOID = _x509()
        if not (self.ca_cert.exists() and self.ca_key.exists()):
            key, pem = new_key()
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"DashHub server CA {os.urandom(4).hex()}")])
            cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                    .serial_number(x509.random_serial_number()).not_valid_before(_now() - datetime.timedelta(days=1))
                    .not_valid_after(_now() + datetime.timedelta(days=CA_DAYS))
                    .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                    .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                                 key_encipherment=False, data_encipherment=False, key_agreement=False,
                                                 encipher_only=False, decipher_only=False), critical=True)
                    .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                    .sign(key, hashes.SHA256()))
            _write_private(self.ca_key, pem)
            self.ca_cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            for stale in (self.cert, self.key):
                stale.unlink(missing_ok=True)
        names, ips = local_names(self.extra_names)
        if not self._leaf_covers(names, ips):
            self._issue_leaf(names, ips)
        return self

    def _ca(self):
        x509, *_ = _x509()
        return x509.load_pem_x509_certificate(self.ca_cert.read_bytes()), load_key(self.ca_key.read_bytes())

    def _leaf_covers(self, names, ips):
        if not (self.cert.exists() and self.key.exists()):
            return False
        x509, *_ = _x509()
        try:
            cert = x509.load_pem_x509_certificate(self.cert.read_bytes())
            san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        except Exception:
            return False
        have_names = set(san.get_values_for_type(x509.DNSName))
        have_ips = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
        fresh = cert.not_valid_after_utc - _now() > datetime.timedelta(days=30)
        return fresh and set(names) <= have_names and set(ips) <= have_ips

    def _issue_leaf(self, names, ips):
        x509, hashes, serialization, _, ExtendedKeyUsageOID, NameOID = _x509()
        ca, ca_key = self._ca()
        key, pem = new_key()
        san = [x509.DNSName(n) for n in names] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0] if names else "dashhub")]))
                .issuer_name(ca.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(_now() - datetime.timedelta(days=1)).not_valid_after(_now() + datetime.timedelta(days=LEAF_DAYS))
                .add_extension(x509.SubjectAlternativeName(san), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                .sign(ca_key, hashes.SHA256()))
        _write_private(self.key, pem)
        self.cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + self.ca_cert.read_bytes())

    def ca_pem(self):
        return self.ca_cert.read_text("ascii")

    def ca_fingerprint(self):
        return pem_fingerprint(self.ca_pem())

    def sign_request(self, csr_pem, client_id):
        """Sign a PC's certificate request. The request must carry a valid signature of its own key."""
        x509, hashes, serialization, ec, ExtendedKeyUsageOID, NameOID = _x509()
        csr = x509.load_pem_x509_csr(csr_pem.encode() if isinstance(csr_pem, str) else csr_pem)
        if not csr.is_signature_valid:
            raise ValueError("bad signature")
        public = csr.public_key()
        if not isinstance(public, ec.EllipticCurvePublicKey):
            raise ValueError("unsupported key")
        ca, ca_key = self._ca()
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, client_id)]))
                .issuer_name(ca.subject).public_key(public).serial_number(x509.random_serial_number())
                .not_valid_before(_now() - datetime.timedelta(days=1)).not_valid_after(_now() + datetime.timedelta(days=CLIENT_DAYS))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                .sign(ca_key, hashes.SHA256()))
        der = cert.public_bytes(serialization.Encoding.DER)
        return cert.public_bytes(serialization.Encoding.PEM).decode("ascii"), fingerprint(der)

    def server_context(self):
        """TLS for the server's secure port. A PC shows its certificate; a browser shows none and is still let in,
        so each request checks for itself whether it needs a PC."""
        ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.cert, self.key)
        ctx.load_verify_locations(cafile=str(self.ca_cert))
        ctx.verify_mode = ssl.CERT_OPTIONAL
        return ctx


def certificate_request(key, name="dashhub-pc"):
    x509, hashes, serialization, _, _, NameOID = _x509()
    csr = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name[:60] or "pc")]))
    return csr.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode("ascii")


def client_context(ca_pem, cert_path=None, key_path=None):
    """TLS for a PC: trust only the pinned authority of its server. The server's address may change (DHCP), so the
    name is not checked; the pinned authority is what proves it is the right server."""
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cadata=ca_pem)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_REQUIRED
    if cert_path and key_path:
        ctx.load_cert_chain(str(cert_path), str(key_path))
    return ctx


def unverified_context():
    """Only to fetch the authority whose fingerprint the PC already holds from the pairing link."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def peer_fingerprint(transport):
    ssl_object = transport.get_extra_info("ssl_object") if transport else None
    der = ssl_object.getpeercert(binary_form=True) if ssl_object else None
    return fingerprint(der) if der else None


def write_private(path, data):
    _write_private(Path(path), data if isinstance(data, bytes) else data.encode())
