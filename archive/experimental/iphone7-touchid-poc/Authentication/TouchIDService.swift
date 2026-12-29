import Foundation
import LocalAuthentication

public enum BiometryStatus: Equatable {
    case readyTouchID
    case noHardware
    case notEnrolled
    case lockedOut
    case otherError(String)
}

public enum BiometryAuthResult {
    case success(LAContext)
    case fingerprintMismatch
    case userCancelled
    case notEnrolled
    case lockedOut
    case hardwareUnavailable
    case failure(String)
}

public final class TouchIDService {
    public static let shared = TouchIDService()

    private init() {}

    /// Inspects whether physical Touch ID is available and enrolled.
    /// Strictly checks for .touchID and forbids device passcode substitution.
    public func checkBiometricAvailability() -> (status: BiometryStatus, description: String) {
        let context = LAContext()
        var authError: NSError?

        let canEvaluate = context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &authError)

        if #available(iOS 11.0, *) {
            guard context.biometryType == .touchID else {
                if context.biometryType == .faceID {
                    return (.noHardware, "Device has Face ID, not Touch ID.")
                }
                return (.noHardware, "No biometric hardware detected on this device.")
            }
        }

        if canEvaluate {
            return (.readyTouchID, "Touch ID hardware is available and enrolled.")
        }

        guard let error = authError else {
            return (.otherError("Unknown biometric evaluation failure."), "Unknown error.")
        }

        switch error.code {
        case LAError.biometryNotEnrolled.rawValue:
            return (.notEnrolled, "No fingerprints enrolled in iOS Settings > Touch ID & Passcode.")
        case LAError.biometryLockout.rawValue:
            return (.lockedOut, "Touch ID is locked out due to too many failed attempts. Unlock device with passcode.")
        case LAError.biometryNotAvailable.rawValue:
            return (.noHardware, "Touch ID sensor hardware is disabled or unavailable.")
        default:
            return (.otherError(error.localizedDescription), error.localizedDescription)
        }
    }

    /// Prompts the user with physical Touch ID.
    /// Uses strictly .deviceOwnerAuthenticationWithBiometrics to prevent passcode fallback.
    public func authenticateWithTouchID(
        reason: String = "Touch ID is required to authorize your attendance signature.",
        completion: @escaping (BiometryAuthResult) -> Void
    ) {
        let context = LAContext()
        context.localizedCancelTitle = "Cancel Attendance"
        context.localizedFallbackTitle = "" // Strictly disable passcode fallback option

        var authError: NSError?
        guard context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &authError) else {
            if let error = authError {
                switch error.code {
                case LAError.biometryNotEnrolled.rawValue:
                    completion(.notEnrolled)
                case LAError.biometryLockout.rawValue:
                    completion(.lockedOut)
                case LAError.biometryNotAvailable.rawValue:
                    completion(.hardwareUnavailable)
                default:
                    completion(.failure(error.localizedDescription))
                }
            } else {
                completion(.hardwareUnavailable)
            }
            return
        }

        context.evaluatePolicy(
            .deviceOwnerAuthenticationWithBiometrics,
            localizedReason: reason
        ) { success, error in
            DispatchQueue.main.async {
                if success {
                    // Return the authenticated context to be consumed by Secure Enclave signing
                    completion(.success(context))
                    return
                }

                guard let laError = error as? LAError else {
                    completion(.failure(error?.localizedDescription ?? "Authentication failed."))
                    return
                }

                switch laError.code {
                case .authenticationFailed:
                    completion(.fingerprintMismatch)
                case .userCancel, .appCancel, .systemCancel:
                    completion(.userCancelled)
                case .biometryNotEnrolled:
                    completion(.notEnrolled)
                case .biometryLockout:
                    completion(.lockedOut)
                case .biometryNotAvailable:
                    completion(.hardwareUnavailable)
                default:
                    completion(.failure(laError.localizedDescription))
                }
            }
        }
    }
}
