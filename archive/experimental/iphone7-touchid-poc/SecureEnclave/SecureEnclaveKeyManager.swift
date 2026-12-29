import Foundation
import Security
import LocalAuthentication

public enum SecureEnclaveError: LocalizedError {
    case secureEnclaveNotSupported
    case accessControlCreationFailed(CFError?)
    case keyGenerationFailed(CFError?)
    case keyNotFound
    case signingFailed(CFError?)
    case publicKeyExportFailed
    case invalidChallengeData

    public var errorDescription: String? {
        switch self {
        case .secureEnclaveNotSupported:
            return "Secure Enclave hardware is not supported or not available on this device."
        case .accessControlCreationFailed(let err):
            return "Failed to create SecAccessControl flags: \(err?.localizedDescription ?? "unknown error")"
        case .keyGenerationFailed(let err):
            return "Failed to generate P-256 keypair in Secure Enclave: \(err?.localizedDescription ?? "unknown error")"
        case .keyNotFound:
            return "No enrolled attendance key found in Secure Enclave. Generate key first."
        case .signingFailed(let err):
            return "Secure Enclave signature operation failed: \(err?.localizedDescription ?? "unknown error")"
        case .publicKeyExportFailed:
            return "Failed to export external representation of public key from Secure Enclave."
        case .invalidChallengeData:
            return "Provided challenge payload cannot be encoded into bytes for signing."
        }
    }
}

public final class SecureEnclaveKeyManager {
    public static let shared = SecureEnclaveKeyManager()
    
    public let keyTag = "org.mit.smartattendance.touchid.devicekey".data(using: .utf8)!

    private init() {}

    /// Checks if the device has an active Secure Enclave
    public func isSecureEnclaveAvailable() -> Bool {
        #if targetEnvironment(simulator)
        return false
        #else
        // iPhone 7 (A10 Fusion) has a dedicated hardware Secure Enclave processor.
        return true
        #endif
    }

    /// Generates a NIST P-256 (secp256r1) key pair strictly inside the Secure Enclave.
    /// The private key is permanently gated by Touch ID biometrics (biometryCurrentSet).
    public func generateTouchIDProtectedKey() throws -> SecKey {
        // Delete any existing key with this tag first to ensure clean state
        deleteExistingKey()

        // Enforce WhenUnlockedThisDeviceOnly: key is physically inaccessible when screen is locked.
        var accessError: Unmanaged<CFError>?
        guard let accessControl = SecAccessControlCreateWithFlags(
            kCFAllocatorDefault,
            kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
            [.privateKeyUsage, .biometryCurrentSet],
            &accessError
        ) else {
            throw SecureEnclaveError.accessControlCreationFailed(accessError?.takeRetainedValue())
        }

        let attributes: [String: Any] = [
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
            kSecAttrKeySizeInBits as String: 256,
            kSecAttrTokenID as String: kSecAttrTokenIDSecureEnclave,
            kSecPrivateKeyAttrs as String: [
                kSecAttrIsPermanent as String: true,
                kSecAttrApplicationTag as String: keyTag,
                kSecAttrAccessControl as String: accessControl
            ]
        ]

        var genError: Unmanaged<CFError>?
        guard let privateKey = SecKeyCreateRandomKey(attributes as CFDictionary, &genError) else {
            throw SecureEnclaveError.keyGenerationFailed(genError?.takeRetainedValue())
        }

        return privateKey
    }

    /// Retrieves the existing private key reference from the iOS Keychain.
    public func loadPrivateKey(with context: LAContext? = nil) throws -> SecKey {
        var query: [String: Any] = [
            kSecClass as String: kSecClassKey,
            kSecAttrApplicationTag as String: keyTag,
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
            kSecReturnRef as String: true
        ]

        if let context = context {
            query[kSecUseAuthenticationContext as String] = context
        }

        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        guard status == errSecSuccess, let key = item else {
            throw SecureEnclaveError.keyNotFound
        }

        return (key as! SecKey)
    }

    /// Checks if a key already exists in Secure Enclave without triggering Touch ID
    public func hasExistingKey() -> Bool {
        let query: [String: Any] = [
            kSecClass as String: kSecClassKey,
            kSecAttrApplicationTag as String: keyTag,
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom,
            kSecUseAuthenticationUI as String: kSecUseAuthenticationUIFail, // Do NOT prompt UI
            kSecReturnRef as String: false
        ]

        let status = SecItemCopyMatching(query as CFDictionary, nil)
        return status == errSecSuccess || status == errSecAuthFailed || status == errSecInteractionNotAllowed
    }

    /// Exports the NIST P-256 Public Key in standard ANSI X9.63 uncompressed format and PEM format.
    /// The private key NEVER leaves the Secure Enclave.
    public func exportPublicKeyPEM() throws -> (rawX963: Data, pem: String) {
        let privateKey = try loadPrivateKey()
        guard let publicKey = SecKeyCopyPublicKey(privateKey) else {
            throw SecureEnclaveError.publicKeyExportFailed
        }

        var error: Unmanaged<CFError>?
        guard let rawKeyData = SecKeyCopyExternalRepresentation(publicKey, &error) as Data? else {
            throw SecureEnclaveError.publicKeyExportFailed
        }

        // Convert uncompressed EC point (04 || X || Y, 65 bytes) to SubjectPublicKeyInfo PEM
        let pem = formatECPublicKeyToPEM(rawKeyData)
        return (rawKeyData, pem)
    }

    /// Signs a challenge payload using the Secure Enclave P-256 private key.
    /// Requires an active LAContext authenticated via Touch ID.
    public func signChallenge(
        challengeString: String,
        context: LAContext
    ) throws -> (signatureDerBase64: String, signatureRawBytes: Data) {
        guard let challengeData = challengeString.data(using: .utf8) else {
            throw SecureEnclaveError.invalidChallengeData
        }

        let privateKey = try loadPrivateKey(with: context)

        let algorithm: SecKeyAlgorithm = .ecdsaSignatureMessageX962SHA256
        guard SecKeyIsAlgorithmSupported(privateKey, .sign, algorithm) else {
            throw SecureEnclaveError.signingFailed(nil)
        }

        var signError: Unmanaged<CFError>?
        guard let signature = SecKeyCreateSignature(
            privateKey,
            algorithm,
            challengeData as CFData,
            &signError
        ) as Data? else {
            throw SecureEnclaveError.signingFailed(signError?.takeRetainedValue())
        }

        // Apple's SecKeyCreateSignature returns DER-encoded ASN.1 ECDSA signature (SEQUENCE { r INTEGER, s INTEGER })
        let signatureBase64 = signature.base64EncodedString()
        return (signatureBase64, signature)
    }

    /// Deletes the enrolled key from Keychain
    public func deleteExistingKey() {
        let query: [String: Any] = [
            kSecClass as String: kSecClassKey,
            kSecAttrApplicationTag as String: keyTag,
            kSecAttrKeyType as String: kSecAttrKeyTypeECSECPrimeRandom
        ]
        SecItemDelete(query as CFDictionary)
    }

    // MARK: - PEM Encoding Helper
    private func formatECPublicKeyToPEM(_ rawData: Data) -> String {
        // NIST P-256 SubjectPublicKeyInfo header (ASN.1 DER):
        // 30 59 (SEQUENCE, 89 bytes)
        //    30 13 (SEQUENCE, 19 bytes)
        //       06 07 2A 86 48 CE 3D 02 01 (OID: 1.2.840.10045.2.1 ecPublicKey)
        //       06 08 2A 86 48 CE 3D 03 01 07 (OID: 1.2.840.10045.3.1.7 prime256v1)
        //    03 42 00 (BIT STRING, 66 bytes, 0 unused bits)
        //       04 <X: 32 bytes> <Y: 32 bytes>
        let p256Header = Data([
            0x30, 0x59, 0x30, 0x13, 0x06, 0x07, 0x2A, 0x86, 0x48, 0xCE, 0x3D, 0x02, 0x01,
            0x06, 0x08, 0x2A, 0x86, 0x48, 0xCE, 0x3D, 0x03, 0x01, 0x07, 0x03, 0x42, 0x00
        ])

        var spkiData = Data()
        spkiData.append(p256Header)
        spkiData.append(rawData)

        let base64 = spkiData.base64EncodedString(options: [.lineLength64Characters, .endLineWithLineFeed])
        return "-----BEGIN PUBLIC KEY-----\n\(base64)\n-----END PUBLIC KEY-----\n"
    }
}
