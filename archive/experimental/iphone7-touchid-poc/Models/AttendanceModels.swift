import Foundation

// MARK: - Ingestion Challenge from Gateway
public struct AttendanceChallenge: Codable, Identifiable {
    public var id: String { challengeId }
    public let challengeId: String
    public let payload: String
    public let expiresAt: Date
    public let sessionId: String
    public let serverNonce: String

    enum CodingKeys: String, CodingKey {
        case challengeId = "challenge_id"
        case payload
        case expiresAt = "expires_at"
        case sessionId = "session_id"
        case serverNonce = "server_nonce"
    }

    public init(challengeId: String, payload: String, expiresAt: Date, sessionId: String, serverNonce: String) {
        self.challengeId = challengeId
        self.payload = payload
        self.expiresAt = expiresAt
        self.sessionId = sessionId
        self.serverNonce = serverNonce
    }
}

// MARK: - Signed Attendance Proof for Kiosk Verification
public struct SignedAttendanceProof: Codable {
    public let studentId: String
    public let deviceId: String
    public let challengeId: String
    public let signatureDerBase64: String
    public let timestamp: String
    public let payloadVersion: String

    enum CodingKeys: String, CodingKey {
        case studentId = "student_id"
        case deviceId = "device_id"
        case challengeId = "challenge_id"
        case signatureDerBase64 = "signature_der_base64"
        case timestamp
        case payloadVersion = "payload_version"
    }

    public init(studentId: String, deviceId: String, challengeId: String, signatureDerBase64: String) {
        self.studentId = studentId
        self.deviceId = deviceId
        self.challengeId = challengeId
        self.signatureDerBase64 = signatureDerBase64
        self.timestamp = ISO8601DateFormatter().string(from: Date())
        self.payloadVersion = "v1.0-touchid-sep"
    }
}

// MARK: - Device Enrollment Request
public struct DeviceEnrollmentPayload: Codable {
    public let studentId: String
    public let deviceId: String
    public let publicKeyPem: String
    public let deviceModel: String
    public let platform: String
    public let osVersion: String
    public let enrollmentTimestamp: String

    enum CodingKeys: String, CodingKey {
        case studentId = "student_id"
        case deviceId = "device_id"
        case publicKeyPem = "public_key_pem"
        case deviceModel = "device_model"
        case platform
        case osVersion = "os_version"
        case enrollmentTimestamp = "enrollment_timestamp"
    }

    public init(studentId: String, deviceId: String, publicKeyPem: String, deviceModel: String, platform: String, osVersion: String) {
        self.studentId = studentId
        self.deviceId = deviceId
        self.publicKeyPem = publicKeyPem
        self.deviceModel = deviceModel
        self.platform = platform
        self.osVersion = osVersion
        self.enrollmentTimestamp = ISO8601DateFormatter().string(from: Date())
    }
}

// MARK: - Verification Response from Gateway
public struct VerificationResponse: Codable {
    public let success: Bool
    public let message: String
    public let studentId: String?
    public let verifiedAt: String?

    enum CodingKeys: String, CodingKey {
        case success
        case message
        case studentId = "student_id"
        case verifiedAt = "verified_at"
    }
}
