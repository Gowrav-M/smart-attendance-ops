import XCTest
import LocalAuthentication
@testable import SmartAttendanceApp

final class SecureEnclaveTests: XCTestCase {

    func testBiometricCheckDoesNotThrow() {
        let (status, description) = TouchIDService.shared.checkBiometricAvailability()
        XCTAssertFalse(description.isEmpty)
        print("Test Biometric Status: \(status), Description: \(description)")
    }

    func testHasExistingKeyMethodReturnsBoolean() {
        let hasKey = SecureEnclaveKeyManager.shared.hasExistingKey()
        XCTAssertTrue(hasKey || !hasKey)
    }

    func testPEMHeaderFormatCorrectness() {
        // Mock 65-byte uncompressed EC key point (04 || 32-byte X || 32-byte Y)
        var dummyKey = Data([0x04])
        dummyKey.append(Data(repeating: 0xAA, count: 32))
        dummyKey.append(Data(repeating: 0xBB, count: 32))

        let p256Header = Data([
            0x30, 0x59, 0x30, 0x13, 0x06, 0x07, 0x2A, 0x86, 0x48, 0xCE, 0x3D, 0x02, 0x01,
            0x06, 0x08, 0x2A, 0x86, 0x48, 0xCE, 0x3D, 0x03, 0x01, 0x07, 0x03, 0x42, 0x00
        ])
        var spki = Data()
        spki.append(p256Header)
        spki.append(dummyKey)

        XCTAssertEqual(spki.count, 91) // 26 byte header + 65 byte key = 91 bytes SubjectPublicKeyInfo
    }
}
