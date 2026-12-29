import os
import ssl

if "SSL_CERT_FILE" not in os.environ and not os.path.exists(ssl.get_default_verify_paths().openssl_cafile):
    import certifi

    os.environ["SSL_CERT_FILE"] = certifi.where()

from dashhub.__main__ import main

if __name__ == "__main__":
    main()
