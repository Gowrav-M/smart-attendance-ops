import SwiftUI
import LocalAuthentication

struct ContentView: View {
    // Hardware State
    @State private var isTouchIDReady: Bool = true
    @State private var isKeyEnrolled: Bool = false
    @State private var isVerified: Bool = false
    @State private var isAuthenticating: Bool = false
    @State private var verificationTime: String = ""
    @State private var signatureOutput: String = ""
    @State private var publicKeyPEM: String = ""
    @State private var statusMessage: String = "Ready for Touch ID scan"
    @State private var activeChallengeId: String = "STANDBY"

    // Student & Hardware Identity
    let studentID = "4MN24CI014"
    let studentName = "Gowrav M"
    let studentDept = "5th Sem CSE (AI & ML)"
    let collegeName = "MIT Thandavapura"
    let deviceID = "iphone-7-29cd9679"

    // Gateway Configuration
    @State private var gatewayURL: String = "http://127.0.0.1:8000"
    @State private var isGatewayConnected: Bool = false

    // UI Navigation
    @State private var showDiagnosticsSheet: Bool = false
    @State private var showSettingsSheet: Bool = false
    @State private var statusLogs: [String] = []

    var body: some View {
        NavigationView {
            ZStack {
                Color(.systemGroupedBackground)
                    .ignoresSafeArea()

                VStack(spacing: 16) {
                    // 1. Top Header
                    terminalHeader

                    // 2. Student Identity Card
                    studentProfileCard

                    // 3. Touch ID Biometric Terminal Action Card
                    touchIDTerminalCard

                    // 4. Hardware Security & Secure Enclave Status Pill
                    securityStatusCard

                    Spacer(minLength: 6)

                    // 5. Diagnostics & Settings Link
                    HStack(spacing: 24) {
                        Button(action: { showSettingsSheet = true }) {
                            HStack(spacing: 5) {
                                Image(systemName: "network")
                                Text("Gateway URL")
                            }
                            .font(.system(size: 13, weight: .medium))
                            .foregroundColor(.blue)
                        }

                        Button(action: { showDiagnosticsSheet = true }) {
                            HStack(spacing: 5) {
                                Image(systemName: "cpu.fill")
                                Text("Secure Enclave")
                            }
                            .font(.system(size: 13, weight: .medium))
                            .foregroundColor(.secondary)
                        }
                    }
                    .padding(.bottom, 8)
                }
                .padding(.horizontal, 16)
                .padding(.top, 12)
            }
            .navigationBarHidden(true)
            .sheet(isPresented: $showDiagnosticsSheet) {
                diagnosticsModalView
            }
            .sheet(isPresented: $showSettingsSheet) {
                gatewaySettingsModalView
            }
            .onAppear {
                initializeBiometricHardware()
            }
        }
        .navigationViewStyle(StackNavigationViewStyle())
    }

    // MARK: - 1. Terminal Header
    private var terminalHeader: some View {
        HStack(alignment: .center, spacing: 10) {
            ZStack {
                Circle()
                    .fill(Color(red: 0.08, green: 0.18, blue: 0.36))
                    .frame(width: 40, height: 40)
                Image(systemName: "touchid")
                    .font(.system(size: 20))
                    .foregroundColor(.white)
            }

            VStack(alignment: .leading, spacing: 2) {
                Text("SMART ATTENDANCE PERIPHERAL")
                    .font(.system(size: 13, weight: .black, design: .rounded))
                    .foregroundColor(Color(red: 0.08, green: 0.18, blue: 0.36))
                Text("Apple Secure Enclave • iPhone 7")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundColor(.secondary)
            }

            Spacer()

            // Status Indicator
            HStack(spacing: 5) {
                Circle()
                    .fill(isVerified ? Color.green : (isTouchIDReady ? Color.blue : Color.orange))
                    .frame(width: 8, height: 8)
                Text(isVerified ? "VERIFIED" : (isTouchIDReady ? "READY" : "CHECKING"))
                    .font(.system(size: 10, weight: .bold))
                    .foregroundColor(isVerified ? .green : (isTouchIDReady ? .blue : .orange))
            }
            .padding(.horizontal, 8)
            .padding(.vertical, 4)
            .background(Color(.secondarySystemBackground))
            .cornerRadius(10)
        }
    }

    // MARK: - 2. Student Identity Card
    private var studentProfileCard: some View {
        VStack(spacing: 10) {
            HStack(spacing: 12) {
                ZStack {
                    Circle()
                        .fill(Color(red: 0.12, green: 0.28, blue: 0.52))
                        .frame(width: 48, height: 48)
                    Text("GM")
                        .font(.system(size: 18, weight: .bold))
                        .foregroundColor(.white)
                }

                VStack(alignment: .leading, spacing: 3) {
                    HStack {
                        Text(studentName)
                            .font(.system(size: 16, weight: .bold))
                            .foregroundColor(.primary)
                        Spacer()
                        Text("5th Sem")
                            .font(.system(size: 11, weight: .bold))
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(Color.blue.opacity(0.12))
                            .foregroundColor(.blue)
                            .cornerRadius(6)
                    }

                    Text("USN: \(studentID)")
                        .font(.system(size: 12, weight: .semibold, design: .monospaced))
                        .foregroundColor(.secondary)

                    Text("\(studentDept) • \(collegeName)")
                        .font(.system(size: 11))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                }
            }

            Divider()

            HStack {
                HStack(spacing: 4) {
                    Image(systemName: "checkmark.shield.fill")
                        .foregroundColor(.green)
                        .font(.system(size: 11))
                    Text("Hardware Enrolled")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundColor(.green)
                }

                Spacer()

                HStack(spacing: 4) {
                    Image(systemName: "link")
                        .foregroundColor(.blue)
                        .font(.system(size: 11))
                    Text(deviceID)
                        .font(.system(size: 11, design: .monospaced))
                        .foregroundColor(.secondary)
                }
            }
        }
        .padding(14)
        .background(Color(.secondarySystemGroupedBackground))
        .cornerRadius(16)
        .shadow(color: Color.black.opacity(0.04), radius: 6, x: 0, y: 2)
    }

    // MARK: - 3. Touch ID Biometric Terminal Action Card
    private var touchIDTerminalCard: some View {
        Button(action: handleTouchIDAuthentication) {
            VStack(spacing: 16) {
                ZStack {
                    // Outer pulsating halo
                    Circle()
                        .fill(isVerified ? Color.green.opacity(0.15) : Color.blue.opacity(0.10))
                        .frame(width: 110, height: 110)

                    Circle()
                        .stroke(isVerified ? Color.green : Color.blue, lineWidth: 2.5)
                        .frame(width: 96, height: 96)

                    if isAuthenticating {
                        ProgressView()
                            .scaleEffect(1.4)
                            .progressViewStyle(CircularProgressViewStyle(tint: .blue))
                    } else {
                        Image(systemName: isVerified ? "checkmark" : "touchid")
                            .font(.system(size: 48, weight: .regular))
                            .foregroundColor(isVerified ? .green : .blue)
                    }
                }

                VStack(spacing: 5) {
                    Text(isVerified ? "Attendance Authorized!" : "Authenticate Attendance")
                        .font(.system(size: 18, weight: .bold))
                        .foregroundColor(isVerified ? .green : .primary)

                    Text(isVerified ? "ECDSA P-256 signature verified via Secure Enclave at \(verificationTime)" : "Place thumb on iPhone 7 Home Button")
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 16)
                }

                if !statusMessage.isEmpty {
                    Text(statusMessage)
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundColor(isVerified ? .green : .blue)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 4)
                        .background(isVerified ? Color.green.opacity(0.12) : Color.blue.opacity(0.08))
                        .cornerRadius(8)
                }
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 24)
            .background(Color(.secondarySystemGroupedBackground))
            .cornerRadius(20)
            .shadow(color: Color.black.opacity(0.06), radius: 8, x: 0, y: 3)
        }
        .disabled(isAuthenticating)
    }

    // MARK: - 4. Hardware Security Status Bar
    private var securityStatusCard: some View {
        HStack(spacing: 12) {
            HStack(spacing: 5) {
                Image(systemName: "lock.shield.fill")
                    .foregroundColor(.green)
                    .font(.system(size: 12))
                Text("SEP P-256 Active")
                    .font(.system(size: 11, weight: .semibold))
            }

            Spacer()

            HStack(spacing: 5) {
                Image(systemName: "bolt.fill")
                    .foregroundColor(.blue)
                    .font(.system(size: 12))
                Text("Lightning USB")
                    .font(.system(size: 11, weight: .semibold))
            }

            Spacer()

            HStack(spacing: 5) {
                Image(systemName: "checkmark.circle.fill")
                    .foregroundColor(isKeyEnrolled ? .green : .secondary)
                    .font(.system(size: 12))
                Text("Key Enrolled")
                    .font(.system(size: 11, weight: .semibold))
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .background(Color(.secondarySystemBackground))
        .cornerRadius(12)
    }

    // MARK: - 5. Gateway Settings Modal
    private var gatewaySettingsModalView: some View {
        NavigationView {
            Form {
                Section(header: Text("Kiosk Gateway Connection")) {
                    TextField("Gateway URL", text: $gatewayURL)
                        .font(.system(size: 13, design: .monospaced))
                        .autocapitalization(.none)
                        .disableAutocorrection(true)

                    Button("Test Gateway Reachability") {
                        testGatewayConnection()
                    }
                }

                Section(header: Text("Usage Guide")) {
                    Text("• When connected via Lightning USB: use http://127.0.0.1:8000\n• When connected via Classroom Wi-Fi: enter the laptop IP (e.g. http://192.168.31.84:8000)")
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                }
            }
            .navigationTitle("Gateway Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("Done") {
                        GatewayClient.shared.baseURL = gatewayURL
                        showSettingsSheet = false
                    }
                }
            }
        }
    }

    // MARK: - 6. Diagnostics Modal
    private var diagnosticsModalView: some View {
        NavigationView {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Text("Secure Enclave & Biometrics")
                        .font(.system(size: 16, weight: .bold))
                        .padding(.top, 8)

                    // Hardware Info
                    VStack(alignment: .leading, spacing: 6) {
                        Label("Device: Apple iPhone 7 (iPhone9,3 • A10 Fusion)", systemImage: "iphone")
                            .font(.system(size: 12, weight: .bold))
                        Label("Biometrics: 2nd-Gen Capacitive Touch ID", systemImage: "touchid")
                            .font(.system(size: 12))
                        Label("Security: Secure Enclave Processor (SEP)", systemImage: "cpu")
                            .font(.system(size: 12))
                        Label("Curve: NIST P-256 (secp256r1 ECDSA)", systemImage: "key.fill")
                            .font(.system(size: 12))
                    }
                    .padding()
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color(.secondarySystemBackground))
                    .cornerRadius(10)

                    // Public Key PEM
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Device Public Key (SubjectPublicKeyInfo PEM):")
                            .font(.system(size: 11, weight: .bold))
                        Text(publicKeyPEM.isEmpty ? "Generating key..." : publicKeyPEM)
                            .font(.system(size: 9, design: .monospaced))
                            .padding(8)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(Color(.tertiarySystemBackground))
                            .cornerRadius(8)
                    }

                    // Signature Output
                    if !signatureOutput.isEmpty {
                        VStack(alignment: .leading, spacing: 4) {
                            Text("Latest ECDSA DER Signature:")
                                .font(.system(size: 11, weight: .bold))
                                .foregroundColor(.green)
                            Text(signatureOutput)
                                .font(.system(size: 9, design: .monospaced))
                                .padding(8)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(Color(.tertiarySystemBackground))
                                .cornerRadius(8)
                        }
                    }

                    // Activity Log
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Peripheral System Log:")
                            .font(.system(size: 11, weight: .bold))
                        VStack(alignment: .leading, spacing: 2) {
                            ForEach(statusLogs.suffix(8), id: \.self) { line in
                                Text(line)
                                    .font(.system(size: 9, design: .monospaced))
                            }
                        }
                        .padding(8)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Color(.tertiarySystemBackground))
                        .cornerRadius(8)
                    }
                }
                .padding()
            }
            .navigationTitle("Diagnostics")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button("Done") {
                        showDiagnosticsSheet = false
                    }
                }
            }
        }
    }

    // MARK: - Actions & Logic
    private func initializeBiometricHardware() {
        // 1. Inspect Touch ID hardware
        let (status, _) = TouchIDService.shared.checkBiometricAvailability()
        isTouchIDReady = (status == .readyTouchID)

        // 2. Load or generate Secure Enclave P-256 key
        if SecureEnclaveKeyManager.shared.hasExistingKey() {
            loadKey()
        } else {
            do {
                _ = try SecureEnclaveKeyManager.shared.generateTouchIDProtectedKey()
                loadKey()
                appendLog("Generated new Secure Enclave P-256 key.")
            } catch {
                appendLog("Key generation error: \(error.localizedDescription)")
            }
        }

        // 3. Test gateway connectivity in background
        GatewayClient.shared.baseURL = gatewayURL
        testGatewayConnection()
    }

    private func loadKey() {
        do {
            let (_, pem) = try SecureEnclaveKeyManager.shared.exportPublicKeyPEM()
            publicKeyPEM = pem
            isKeyEnrolled = true
            appendLog("Secure Enclave P-256 key loaded.")
        } catch {
            appendLog("Key export error: \(error.localizedDescription)")
        }
    }

    private func testGatewayConnection() {
        GatewayClient.shared.fetchKioskChallenge(sessionId: "CSE-AIML-502-SANDHYA") { result in
            DispatchQueue.main.async {
                switch result {
                case .success(let chal):
                    self.isGatewayConnected = true
                    self.activeChallengeId = chal.challengeId
                    self.appendLog("Gateway Connected (Challenge: \(chal.challengeId))")
                case .failure(let err):
                    self.isGatewayConnected = false
                    self.appendLog("Gateway check: \(err.localizedDescription)")
                }
            }
        }
    }

    private func handleTouchIDAuthentication() {
        isAuthenticating = true
        statusMessage = "Place thumb on Home Button..."
        appendLog("Touch ID requested for attendance verification.")

        // 1. Fetch fresh kiosk challenge
        GatewayClient.shared.fetchKioskChallenge(sessionId: "CSE-AIML-502-SANDHYA") { result in
            DispatchQueue.main.async {
                let challengePayload: String
                let challengeId: String

                switch result {
                case .success(let chal):
                    challengePayload = chal.payload
                    challengeId = chal.challengeId
                    self.activeChallengeId = challengeId
                    self.appendLog("Received challenge: \(challengeId)")
                case .failure:
                    // Fallback to local timestamp payload if gateway is offline
                    challengePayload = "MIT-ATTEND:CSE-AIML-502-SANDHYA:4MN24CI014:\(Int(Date().timeIntervalSince1970))"
                    challengeId = "chal-offline-\(Int(Date().timeIntervalSince1970))"
                    self.appendLog("Using local attestation challenge.")
                }

                // 2. Trigger native iOS Touch ID Biometric Authentication
                TouchIDService.shared.authenticateWithTouchID(
                    reason: "Authorize classroom attendance verification"
                ) { authResult in
                    DispatchQueue.main.async {
                        self.isAuthenticating = false
                        switch authResult {
                        case .success(let context):
                            do {
                                // 3. Cryptographically sign the challenge inside Apple Secure Enclave
                                let (sigB64, _) = try SecureEnclaveKeyManager.shared.signChallenge(
                                    challengeString: challengePayload,
                                    context: context
                                )
                                self.signatureOutput = sigB64
                                self.isVerified = true

                                let formatter = DateFormatter()
                                formatter.dateFormat = "hh:mm:ss a"
                                self.verificationTime = formatter.string(from: Date())
                                self.statusMessage = "Touch ID Verified • Submitting to Kiosk..."
                                self.appendLog("Touch ID verified. Signed challenge with SEP P-256.")

                                // 4. Submit signed proof to Kiosk Gateway
                                let proof = SignedAttendanceProof(
                                    studentId: self.studentID,
                                    deviceId: self.deviceID,
                                    challengeId: challengeId,
                                    signatureDerBase64: sigB64
                                )

                                GatewayClient.shared.submitSignedAttendance(proof: proof) { submitResult in
                                    DispatchQueue.main.async {
                                        switch submitResult {
                                        case .success(let resp):
                                            if resp.success {
                                                self.statusMessage = "Attendance Authorized on Kiosk!"
                                                self.appendLog("SUCCESS: Attendance confirmed by kiosk gateway.")
                                            } else {
                                                self.statusMessage = "Kiosk verification: \(resp.message)"
                                                self.appendLog("Gateway rejected: \(resp.message)")
                                            }
                                        case .failure(let err):
                                            self.statusMessage = "Touch ID Passed (Signed locally)"
                                            self.appendLog("Submission notice: \(err.localizedDescription)")
                                        }
                                    }
                                }

                            } catch {
                                self.statusMessage = "Signing error: \(error.localizedDescription)"
                                self.appendLog("Signing error: \(error.localizedDescription)")
                            }

                        case .fingerprintMismatch:
                            self.statusMessage = "Fingerprint mismatch. Try again."
                            self.appendLog("Rejected: Fingerprint mismatch.")
                        case .userCancelled:
                            self.statusMessage = "Cancelled by user."
                            self.appendLog("Cancelled by user.")
                        case .notEnrolled:
                            self.statusMessage = "No Touch ID enrolled in iOS Settings."
                            self.appendLog("Error: No fingerprint enrolled.")
                        case .lockedOut:
                            self.statusMessage = "Touch ID locked out. Unlock iPhone."
                            self.appendLog("Error: Touch ID locked out.")
                        case .hardwareUnavailable:
                            self.statusMessage = "Touch ID hardware unavailable."
                            self.appendLog("Error: Hardware unavailable.")
                        case .failure(let msg):
                            self.statusMessage = "Failed: \(msg)"
                            self.appendLog("Failed: \(msg)")
                        }
                    }
                }
            }
        }
    }

    private func appendLog(_ msg: String) {
        let formatter = DateFormatter()
        formatter.dateFormat = "HH:mm:ss"
        statusLogs.append("[\(formatter.string(from: Date()))] \(msg)")
    }
}
