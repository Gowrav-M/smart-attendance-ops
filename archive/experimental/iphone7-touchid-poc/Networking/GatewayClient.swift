import Foundation

public enum NetworkError: LocalizedError {
    case invalidURL
    case noData
    case decodingFailed(Error)
    case serverError(Int, String)
    case connectionFailed(Error)

    public var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "The gateway URL is invalid."
        case .noData:
            return "No response data received from gateway."
        case .decodingFailed(let err):
            return "Failed to decode response: \(err.localizedDescription)"
        case .serverError(let code, let msg):
            return "Gateway error [HTTP \(code)]: \(msg)"
        case .connectionFailed(let err):
            return "Cannot connect to gateway: \(err.localizedDescription)"
        }
    }
}

public final class GatewayClient: ObservableObject {
    public static let shared = GatewayClient()

    // Default to localhost:8000 (accessible when tunneled via usbmuxd iproxy)
    @Published public var baseURL: String = "http://127.0.0.1:8000"

    private let session = URLSession(configuration: .default)

    private init() {}

    /// Registers the student device public key with the backend
    public func enrollDevice(
        payload: DeviceEnrollmentPayload,
        completion: @escaping (Result<Bool, NetworkError>) -> Void
    ) {
        guard let url = URL(string: "\(baseURL)/api/v1/auth/enroll-device") else {
            completion(.failure(.invalidURL))
            return
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        do {
            request.httpBody = try JSONEncoder().encode(payload)
        } catch {
            completion(.failure(.decodingFailed(error)))
            return
        }

        session.dataTask(with: request) { data, response, error in
            if let error = error {
                completion(.failure(.connectionFailed(error)))
                return
            }

            guard let httpResponse = response as? HTTPURLResponse else {
                completion(.failure(.noData))
                return
            }

            guard (200...299).contains(httpResponse.statusCode) else {
                let msg = data.flatMap { String(data: $0, encoding: .utf8) } ?? "Unknown error"
                completion(.failure(.serverError(httpResponse.statusCode, msg)))
                return
            }

            completion(.success(true))
        }.resume()
    }

    /// Requests an ephemeral 30-second kiosk attendance challenge
    public func fetchKioskChallenge(
        sessionId: String,
        completion: @escaping (Result<AttendanceChallenge, NetworkError>) -> Void
    ) {
        guard let url = URL(string: "\(baseURL)/api/v1/auth/kiosk-challenge?session_id=\(sessionId)") else {
            completion(.failure(.invalidURL))
            return
        }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"

        session.dataTask(with: request) { data, response, error in
            if let error = error {
                completion(.failure(.connectionFailed(error)))
                return
            }

            guard let data = data else {
                completion(.failure(.noData))
                return
            }

            do {
                let decoder = JSONDecoder()
                decoder.dateDecodingStrategy = .iso8601
                let challenge = try decoder.decode(AttendanceChallenge.self, from: data)
                completion(.success(challenge))
            } catch {
                completion(.failure(.decodingFailed(error)))
            }
        }.resume()
    }

    /// Submits the Touch ID-signed proof to the gateway
    public func submitSignedAttendance(
        proof: SignedAttendanceProof,
        completion: @escaping (Result<VerificationResponse, NetworkError>) -> Void
    ) {
        guard let url = URL(string: "\(baseURL)/api/v1/auth/verify-device") else {
            completion(.failure(.invalidURL))
            return
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        do {
            request.httpBody = try JSONEncoder().encode(proof)
        } catch {
            completion(.failure(.decodingFailed(error)))
            return
        }

        session.dataTask(with: request) { data, response, error in
            if let error = error {
                completion(.failure(.connectionFailed(error)))
                return
            }

            guard let data = data else {
                completion(.failure(.noData))
                return
            }

            do {
                let resp = try JSONDecoder().decode(VerificationResponse.self, from: data)
                completion(.success(resp))
            } catch {
                completion(.failure(.decodingFailed(error)))
            }
        }.resume()
    }
}
