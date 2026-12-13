"""Certificate checking that environment variables cannot change."""

import ssl


def trusted_context(certificate_file=None):
    """Trust one certificate file, or else only the Windows certificate store.

    ssl.create_default_context() is avoided because it also reads SSL_CERT_FILE and
    SSL_CERT_DIR, which would let the environment add a trusted certificate.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # checks the certificate and the name
    if certificate_file:
        context.load_verify_locations(cafile=str(certificate_file))
        return context
    for store in ("ROOT", "CA"):
        for certificate, encoding, _ in ssl.enum_certificates(store):
            if encoding == "x509_asn":
                try:
                    context.load_verify_locations(cadata=certificate)
                except ssl.SSLError:
                    pass  # one unreadable entry in the store must not stop the rest
    return context
