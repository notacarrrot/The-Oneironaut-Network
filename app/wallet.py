from Crypto.PublicKey import ECC
from Crypto.Signature import DSS
from Crypto.Hash import SHA256
import binascii

class Wallet:
    def __init__(self):
        self.key = ECC.generate(curve='P-256')
        self.public_key = self.key.public_key().export_key(format='PEM')
        self.private_key = self.key.export_key(format='PEM')

    def sign(self, data):
        h = SHA256.new(data.encode())
        signer = DSS.new(self.key, 'fips-186-3')
        signature = signer.sign(h)
        return binascii.hexlify(signature).decode()

    @staticmethod
    def verify_signature(public_key, signature, data):
        try:
            key = ECC.import_key(public_key)
            h = SHA256.new(data.encode())
            verifier = DSS.new(key, 'fips-186-3')
            verifier.verify(h, binascii.unhexlify(signature))
            return True
        except (ValueError, TypeError):
            return False
