# Technical Feasibility Decision Report: Shared iPhone 7 Touch ID for Multi-Student Attendance
## Evaluation of Apple LocalAuthentication, BiometricKit, and Secure Enclave Isolation for Multi-Student Identity Binding

**Project:** Smart Attendance Monitoring & Academic Operations Intelligence Platform  
**Document ID:** `REPORT-ARCH-TOUCHID-FEASIBILITY-003`  
**Date:** November 1, 2026  
**Target Hardware Peripheral:** Apple iPhone 7 (`iPhone9,3`, Model A1778, Apple A10 Fusion)  
**Operating System:** iOS 15.8.8 (Build `19H422`, TrollStore 2 / Jailbroken Environment)  
**Host Architecture:** Lenovo LOQ Integrated DirectShow Camera (Index 1) + Windows 11 x86_64  
**Primary Student Test Subject:** Gowrav M (`4MN24CI014`), 5th Sem CSE (AI & ML), MIT Thandavapura  

---

## 1. Executive Summary & Verdict

### Final Verdict: **UNSUPPORTED**

Using a single physical Apple iPhone 7 as a **shared, multi-student biometric identification terminal** (where multiple students enroll separate fingerprints in iOS Settings to authenticate individual USNs) is **technically and architecturally UNSUPPORTED** by Apple's hardware and operating system architecture.

While jailbreak access and TrollStore root helper privileges allow inspection of private frameworks, **no supported or stable mechanism exists in iOS, `BiometricKit`, or the Apple Secure Enclave Processor (SEP) to cryptographically bind distinct student identities to separate enrolled fingers on a single physical device**.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             CRITICAL VERDICT BREAKDOWN                           │
├────────────────────────────────┬───────────────┬─────────────────────────────────┤
│ Evaluation Area                │ Status        │ Technical Cause                 │
├────────────────────────────────┼───────────────┼─────────────────────────────────┤
│ 1. LocalAuthentication API     │ UNSUPPORTED   │ Binary boolean return only      │
│ 2. BiometricKit Private API    │ UNSUPPORTED   │ No cryptographic binding        │
│ 3. Secure Enclave Access (SEP) │ UNSUPPORTED   │ No per-fingerprint key ACLs     │
│ 4. Multi-USN Hardware Binding  │ UNSUPPORTED   │ All fingers unlock same key     │
│ 5. Zero-Trust Non-Repudiation  │ UNSUPPORTED   │ Cannot prove which finger signed│
└────────────────────────────────┴───────────────┴─────────────────────────────────┘
```

---

## 2. Exhaustive Technical Investigation of Core Questions

### Question 1: Can `LocalAuthentication` return a unique, stable identifier for which enrolled fingerprint matched?

**Result: NO / UNSUPPORTED**

#### Technical Evidence:
In the public `LocalAuthentication.framework`, the primary authorization interface is `LAContext`:
```swift
context.evaluatePolicy(
    .deviceOwnerAuthenticationWithBiometrics,
    localizedReason: reason
) { (success: Bool, error: Error?) in
    // Only a primitive Boolean success flag is returned
}
```

1. **Primitive Return Type:** The evaluation callback returns only `(Bool, Error?)`. There are no parameters, dictionary payloads, or return values indicating finger index (`finger_0`, `finger_1`), slot name, or template identifier.
2. **Evaluated Domain State:** `context.evaluatedPolicyDomainState` returns an opaque `Data?` hash representing the *entire biometric enrollment set*. When a user adds, removes, or modifies any fingerprint in iOS Settings, this hash changes completely. However, it does not distinguish which specific finger was scanned during an authentication event.
3. **Architectural Objective:** Apple explicitly designed `LocalAuthentication` for **Device-Owner Authentication (1:1 verification against the device)**, not **Identity Differentiation (1:N matching across multiple users)**.

---

### Question 2: Does any available `BiometricKit` private interface expose a genuine per-finger match identity to an app, rather than simply a match-success event?

**Result: UNSUPPORTED (Non-Viable for Identity Binding)**

#### Technical Evidence:
Inspection of the private framework `BiometricKit.framework` (communicating with `biometrickitd` over Mach/XPC) reveals the following class declarations:
- `BKDeviceTouchID`
- `BKMatchOperation`
- `BKMatchResultInfo`
- `BKIdentity`

When an asynchronous match operation is executed via `BKMatchOperation`:
```objc
@interface BKMatchResultInfo : NSObject
@property (nonatomic, readonly) BKIdentity *identity;
@property (nonatomic, readonly) long long result;
@end

@interface BKIdentity : NSObject
@property (nonatomic, retain) NSUUID *uuid;
@property (nonatomic, copy) NSString *name; // e.g. "Finger 1", "Finger 2"
@property (nonatomic, retain) NSDate *creationTime;
@end
```

While `BKMatchResultInfo.identity` contains a `uuid` and `name`:
1. **Entitlement Restrictions:** Instantiating `BKMatchOperation` requires private entitlements (`com.apple.biometrickit.privileged` or `com.apple.private.biometrics`). While TrollStore allows arbitrary entitlements in the application signature, `biometrickitd` and Apple Mobile File Integrity (AMFI) enforce strict sandbox and daemon checks on iOS 15.
2. **Userspace Ephemeral State:** `BKIdentity` is a high-level metadata abstraction managed in userspace by `biometrickitd`. It is **not** a cryptographic credential.
3. **Unstable Identifiers:** The `NSUUID` is generated during enrollment in the Settings app. If a user deletes and re-adds a finger, or renames "Finger 1" to "Finger 2", the mapping immediately breaks.
4. **No Cryptographic Non-Repudiation:** A callback stating that "Finger 2 matched" is an unauthenticated userspace notification. It cannot be transmitted to the backend as proof of attendance because it lacks a hardware-backed cryptographic signature.

---

### Question 3: Does the Secure Enclave expose any supported per-fingerprint identity binding?

**Result: NO / UNSUPPORTED**

#### Technical Evidence:
In iOS, asymmetric cryptographic keys stored in hardware are managed via Apple's Secure Enclave Processor (SEP) using `Security.framework` and `CryptoTokenKit`:

```swift
let accessControl = SecAccessControlCreateWithFlags(
    kCFAllocatorDefault,
    kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
    [.privateKeyUsage, .biometryCurrentSet], // or .biometryAny
    &accessError
)
```

The underlying Apple Key Store (`AKS`) and Secure Enclave kernel define access policies strictly at the domain level:
- `kSecAccessControlBiometryAny`: Any currently enrolled biometric sample (fingerprint) satisfies the hardware gate.
- `kSecAccessControlBiometryCurrentSet`: The current set of enrolled biometrics satisfies the hardware gate (invalidated if any finger is added or removed).
- `kSecAccessControlUserPresence`: Biometrics or device passcode.

**Hardware Architecture Invariant:**
- The Secure Enclave Processor (SEP) evaluates biometric sensor matches internally.
- When any enrolled finger matches a template stored in the SEP secure database, the SEP issues a global biometric authorization token (`auth_token`).
- The Apple Key Store (AKS) consumes this `auth_token` to unwrap the P-256 private key.
- **There is NO flag, ACL, or attribute in SEP/AKS for a specific fingerprint index or identity (`AKS_POLICY_BIOMETRY_IDENTITY` does not exist).**
- An ECDSA P-256 key generated in the Secure Enclave cannot be configured to unlock *only* for Finger A and reject Finger B. **All enrolled fingers have identical, indiscriminate authorization power over all Enclave keys.**

---

### Question 4: Can three separate fingerprint credentials be independently associated with three USNs on this one physical iPhone?

**Result: NO / UNSUPPORTED**

#### Technical Evidence:
To associate three separate student USNs (`4MN24CI014`, `4MN24CI015`, `4MN24CI016`) with three fingerprints on a single iPhone 7, one would need:
$$\text{Fingerprint}_i \implies \text{PrivateKey}_i \implies \text{Signature}_i(\text{Challenge}) \implies \text{USN}_i$$

Because of the SEP architecture proven in Question 3:
1. If the app generates three keys (`Key_Gowrav`, `Key_Student2`, `Key_Student3`), **any of the three enrolled fingers will unlock all three keys**.
2. If Student 2 touches the sensor, the app cannot prevent `Key_Gowrav` from signing the challenge.
3. Any student whose finger is enrolled in the iPhone's Settings can fraudulently authorize attendance for any other enrolled student on that device.
4. The system degenerates into an honor system where identity is determined by client-side UI selection rather than hardware-enforced biometric proof.

---

### Question 5: Can this be done securely without extracting fingerprint templates, compromising Secure Enclave protections, or relying on an unstable private API?

**Result: NO / UNSUPPORTED**

1. **Extraction of Raw Templates is Physically Impossible:** Touch ID minutiae and ridge vector representations are encrypted using an AES-256 key fused into the A10 Fusion Secure Enclave silicon during manufacturing. Neither userland, the iOS kernel, nor jailbreak hooks can read raw fingerprint templates.
2. **Compromising SEP is Non-Viable:** Bypassing SEP access controls would require a hardware-level bootrom exploit on the SEP core (which is outside the scope of production attendance software).
3. **Private Daemon Hooking is Insecure:** Hooking `biometrickitd` via MobileSubstrate/CydiaSubstrate to capture match indices introduces significant stability risks, breaks with minor iOS updates, and still fails to provide cryptographic integrity to the backend server.

---

## 3. Comparative Architecture Analysis: Shared iPhone 7 vs. Dedicated USB Fingerprint Scanner

| Architectural Attribute | Shared iPhone 7 Touch ID (Apple SEP) | Dedicated Windows USB Scanner (e.g., Mantra MFS100 / SecuGen Hamster Pro 20) |
| :--- | :--- | :--- |
| **Primary Design Paradigm** | **Device-Owner Authentication** (Is this the owner of the iPhone?) | **Institutional Biometric Identification** (Who is this specific individual?) |
| **Template Storage** | Opaque, monolithic, locked inside SEP | ISO/IEC 19794-2 or ANSI-378 minutiae stored in secured database |
| **Identity Matching Type** | Black-box 1:1 match against device lock | Algorithmic 1:1 (Verification) or 1:N (Identification) across all enrolled students |
| **Granular Per-Student Separation** | **UNSUPPORTED** (All fingers share same Enclave key) | **NATIVE & ISOLATED** (Each student has distinct template records indexed by USN) |
| **Cryptographic Binding** | Hardware signature binds to **device**, not student | Minutiae match score bound to USN + Server-side HMAC token |
| **Capacity** | Maximum 5 fingers total (enforced by iOS Settings) | Unlimited students (bounded only by database storage and matching throughput) |
| **Enrollment Workflow** | Requires granting students physical access to device Settings & Passcode | Managed centrally through secure Admin Enrollment Dashboard |
| **False Acceptance Rate (FAR)** | $1:50,000$ (shared across all enrolled fingers) | Configurable threshold (typically $< 1:100,000$) |
| **Cost & Readiness** | Hardware already on hand ($0 additional) | Requires procurement ($25–$40 per terminal) |

---

## 4. Preservation of Existing System Invariants

In accordance with the final architecture constraints:

1. **Preserve Lenovo Camera + YuNet + SFace Implementation:**
   - The primary biometric verification gateway remains running on DirectShow Camera Index 1 (Lenovo LOQ Integrated Camera).
   - Real-time facial detection (YuNet) and feature extraction (MobileFaceNet/SFace) continue to operate with the DPAPI-encrypted vector store (`data/embeddings/enrolled_faces.enc`).
2. **Preserve PAD & Active Liveness:**
   - Dual-stage Presentation Attack Detection (`MiniFASNetV2` + `MiniFASNetV1SE`) and the challenge-response sequence (Blink, Head Nod, Head Turn) remain the primary fail-closed gate.
3. **iPhone 7 Touch ID Scope Boundary:**
   - The native iOS application (`SmartAttendance-iOS-PoC`) on the connected iPhone 7 (`29cd96790e98979c7e40245a6cd6a2563b7b75ec`) remains strictly an **experimental Device-Owner Authentication project (BYOD Model)**.
   - It is bound exclusively to **Gowrav M (`4MN24CI014`)**.
   - It **MUST NOT** be used as a shared multi-student kiosk.
4. **Database & Git Integrity:**
   - The SQLite database schema (`data/attendance.db`) and append-only ledger (`data/ledger.jsonl`) remain unaltered.
   - No additional hardware scanners are purchased or required at this stage.
   - All Git commit history on `origin/main` is intact.

---

## 5. Architectural Recommendation

```
                               ┌────────────────────────────────────────────────────────┐
                               │     Production Architecture Recommendation             │
                               └──────────────────────────┬─────────────────────────────┘
                                                          │
                                     ┌────────────────────┴───────────────────┐
                                     ▼                                        ▼
                   ┌───────────────────────────────────┐    ┌───────────────────────────────────┐
                   │        Model 1: BYOD Model        │    │    Model 2: Kiosk Terminal        │
                   │    (1 Student = 1 Personal Phone) │    │      (Shared Hardware Kiosk)      │
                   ├───────────────────────────────────┤    ├───────────────────────────────────┤
                   │ • Current iPhone 7 implementation │    │ • Dedicated Windows USB Optical   │
                   │ • Student enrolls own phone       │    │   Fingerprint Scanner (Future)    │
                   │ • Touch ID unlocks personal SEP   │    │ • Admin Enrollment Dashboard      │
                   │ • High assurance non-repudiation  │    │ • Per-student ISO minutiae records│
                   │ • Zero cross-student contamination│    │ • Scalable to 60+ students/class  │
                   └───────────────────────────────────┘    └───────────────────────────────────┘
```

### Actionable Conclusion:
Do not attempt to convert the single iPhone 7 into a shared multi-student fingerprint reader. Retain the iPhone 7 companion app as the official cryptographic hardware token for student **Gowrav M (`4MN24CI014`)**. 

When classroom scaling beyond single-device step-up is required in a future phase, evaluate a dedicated Windows USB optical fingerprint scanner integrated with the proposed Admin Enrollment Dashboard.
