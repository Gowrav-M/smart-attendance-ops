# Archived: iPhone 7 Touch ID + Apple Secure Enclave PoC
## Status: EXPERIMENTAL / EXCLUDED FROM ATTENDANCE PRODUCTION

### Overview
This folder contains the experimental native SwiftUI companion application (`SmartAttendance-iOS-PoC`) and associated utilities developed for testing hardware-backed Apple Secure Enclave P-256 cryptographic challenge-response authentication on an Apple iPhone 7 (`iPhone9,3`, iOS 15.8.8, TrollStore 2).

### Architectural Status & Feasibility Decision
As documented in [`reports/iphone7-shared-touchid-multistudent-feasibility.md`](../../../reports/iphone7-shared-touchid-multistudent-feasibility.md), physical hardware evaluation concluded that using a single physical iPhone as a shared multi-student Touch ID attendance terminal is **UNSUPPORTED**:
1. Apple's `LocalAuthentication` framework returns strictly a binary `(Bool, Error?)` outcome and does not expose per-finger identity.
2. The Apple Secure Enclave Processor (SEP) evaluates biometric access control lists (`kSecAccessControlBiometryAny` / `kSecAccessControlBiometryCurrentSet`) globally across the device; it does not support per-fingerprint key binding.
3. Multiple students enrolling fingerprints into iOS Settings cannot be cryptographically distinguished by the Secure Enclave.

### Scope Boundary
- This project is **strictly excluded** from the active classroom attendance production pipeline.
- The classroom attendance system runs as a hardened, multi-layer computer-vision pipeline directly on the Lenovo LOQ laptop.
- No iPhone connection, USB cabling, or `usbmuxd` daemon is required for classroom attendance.
- Preserved for historical reference and future device-token research.
