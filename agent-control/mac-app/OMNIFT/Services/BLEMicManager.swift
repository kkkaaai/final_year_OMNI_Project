@preconcurrency import CoreBluetooth
import Foundation

// MARK: - Constants

private enum BLEConstants {
    static let deviceName = "WearableMic"
    nonisolated(unsafe) static let serviceUUID = CBUUID(string: "4fafc201-1fb5-459e-8fcc-c5c9c331914b")
    nonisolated(unsafe) static let audioTXUUID = CBUUID(string: "beb5483e-36e1-4688-b7f5-ea07361b26a8")
    nonisolated(unsafe) static let commandRXUUID = CBUUID(string: "8d8218b6-97bc-4527-a8db-13094ac06b1d")

    static let sampleRate = 8000
    static let bitsPerSample = 16
    static let channels = 1
    static let maxRecordingSeconds = 10

    static let cmdStart = "CMD_START"
    static let cmdStop = "CMD_STOP"

    static let markerButtonDown = "BUTTON_DOWN"
    static let markerStart = "RECORDING_START"
    static let markerEnd = "RECORDING_END"

    static let reconnectDelay: TimeInterval = 2.0
}

// MARK: - State

enum BLEMicState: Equatable {
    case disconnected
    case scanning
    case connecting
    case connected
    case listening
    case recording
    case error(String)
}

// MARK: - BLEMicManager

@MainActor
final class BLEMicManager: NSObject, ObservableObject {

    @Published var state: BLEMicState = .disconnected
    @Published var completedRecordingURL: URL?

    /// Callback to persist the trusted peripheral UUID on first connection.
    var onTrustedPeripheral: ((String) -> Void)?
    /// Trusted peripheral UUID (empty = trust-on-first-connect).
    var trustedPeripheralID: String = ""

    private var centralManager: CBCentralManager?
    private var peripheral: CBPeripheral?
    private var audioTXChar: CBCharacteristic?
    private var commandRXChar: CBCharacteristic?

    private var pcmBuffer = Data()
    private var isReceivingAudio = false
    private var shouldReconnect = true
    private var reconnectTask: Task<Void, Never>?

    // MARK: - Public API

    func startScanning() {
        shouldReconnect = true

        if centralManager == nil {
            // Initialize on main queue so delegate callbacks arrive on main thread.
            // This avoids Swift 6 concurrency issues with nonisolated delegate methods.
            centralManager = CBCentralManager(delegate: self, queue: .main)
            AppLogger.ble.info("CBCentralManager initialized")
        } else {
            beginScan()
        }
    }

    func stopScanning() {
        shouldReconnect = false
        reconnectTask?.cancel()
        reconnectTask = nil
        centralManager?.stopScan()

        if let p = peripheral {
            centralManager?.cancelPeripheralConnection(p)
        }

        peripheral = nil
        audioTXChar = nil
        commandRXChar = nil
        state = .disconnected
        AppLogger.ble.info("Scanning stopped and disconnected")
    }

    func disconnect() {
        stopScanning()
    }

    func sendCommand(_ command: String) {
        guard let char = commandRXChar,
              let p = peripheral,
              let data = command.data(using: .utf8) else { return }
        p.writeValue(data, for: char, type: .withResponse)
        AppLogger.ble.info("Sent command: \(command)")
    }

    // MARK: - Private: Scanning

    private func beginScan() {
        guard let cm = centralManager, cm.state == .poweredOn else { return }
        guard !cm.isScanning else { return }

        cm.scanForPeripherals(withServices: [BLEConstants.serviceUUID], options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])
        state = .scanning
        AppLogger.ble.info("Scanning for WearableMic...")
    }

    // MARK: - Private: Audio Data Handling

    private func handleAudioData(_ data: Data) {
        if let marker = parseMarker(data) {
            switch marker {
            case BLEConstants.markerButtonDown:
                state = .listening
                AppLogger.ble.info("Button pressed — listening")
            case BLEConstants.markerStart:
                startReceivingAudio()
            case BLEConstants.markerEnd:
                finishReceivingAudio()
            default:
                break
            }
        } else if isReceivingAudio {
            pcmBuffer.append(data)
            enforceMaxDuration()
        }
    }

    /// Checks if data is a known text marker from the wearable firmware.
    /// Only matches exact known marker strings to avoid false positives from PCM data
    /// that happens to contain only printable ASCII bytes.
    private func parseMarker(_ data: Data) -> String? {
        guard data.count <= 20,
              let text = String(data: data, encoding: .utf8)?
                  .trimmingCharacters(in: .whitespacesAndNewlines),
              !text.isEmpty else {
            return nil
        }
        switch text {
        case BLEConstants.markerButtonDown, BLEConstants.markerStart, BLEConstants.markerEnd:
            return text
        default:
            return nil
        }
    }

    private func startReceivingAudio() {
        if isReceivingAudio {
            AppLogger.ble.info("Duplicate RECORDING_START ignored, already receiving")
            return
        }
        pcmBuffer = Data()
        isReceivingAudio = true
        state = .recording
        AppLogger.ble.info("Recording started")
    }

    private func finishReceivingAudio() {
        isReceivingAudio = false
        state = .connected

        guard !pcmBuffer.isEmpty else {
            AppLogger.ble.warning("Empty recording, ignoring")
            return
        }

        let sampleCount = pcmBuffer.count / (BLEConstants.bitsPerSample / 8)
        let durationMs = (sampleCount * 1000) / BLEConstants.sampleRate
        AppLogger.ble.info("Recording complete: \(sampleCount) samples (\(durationMs)ms)")

        if let url = WAVWriter.write(
            pcmData: pcmBuffer,
            sampleRate: BLEConstants.sampleRate,
            bitsPerSample: BLEConstants.bitsPerSample,
            channels: BLEConstants.channels
        ) {
            completedRecordingURL = url
        } else {
            AppLogger.ble.error("Failed to write WAV file")
        }

        pcmBuffer = Data()
    }

    private func enforceMaxDuration() {
        let bytesPerSecond = BLEConstants.sampleRate * (BLEConstants.bitsPerSample / 8) * BLEConstants.channels
        let maxBytes = bytesPerSecond * BLEConstants.maxRecordingSeconds

        if pcmBuffer.count >= maxBytes {
            AppLogger.ble.warning("Max recording duration reached, auto-stopping")
            finishReceivingAudio()
            sendCommand(BLEConstants.cmdStop)
        }
    }

    // MARK: - Private: Reconnection

    private func scheduleReconnect() {
        guard shouldReconnect else { return }
        reconnectTask?.cancel()

        reconnectTask = Task { @MainActor [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(BLEConstants.reconnectDelay * 1_000_000_000))
            guard !Task.isCancelled else { return }
            self?.beginScan()
        }
    }
}

// MARK: - CBCentralManagerDelegate

extension BLEMicManager: CBCentralManagerDelegate {

    nonisolated func centralManagerDidUpdateState(_ central: CBCentralManager) {
        MainActor.assumeIsolated {
            switch central.state {
            case .poweredOn:
                AppLogger.ble.info("Bluetooth powered on")
                self.beginScan()
            case .poweredOff:
                AppLogger.ble.warning("Bluetooth powered off")
                self.state = .error("Bluetooth off")
            case .unauthorized:
                AppLogger.ble.error("Bluetooth unauthorized")
                self.state = .error("Bluetooth unauthorized")
            default:
                AppLogger.ble.info("Bluetooth state: \(central.state.rawValue)")
            }
        }
    }

    nonisolated func centralManager(
        _ central: CBCentralManager,
        didDiscover peripheral: CBPeripheral,
        advertisementData: [String: Any],
        rssi RSSI: NSNumber
    ) {
        let advertisedName = advertisementData[CBAdvertisementDataLocalNameKey] as? String
        MainActor.assumeIsolated {
            let name = peripheral.name ?? advertisedName ?? "unknown"

            let peripheralID = peripheral.identifier.uuidString
            if !self.trustedPeripheralID.isEmpty && self.trustedPeripheralID != peripheralID {
                AppLogger.ble.warning("Rejecting untrusted peripheral: \(peripheralID)")
                return
            }

            AppLogger.ble.info("Found \(name) (RSSI: \(RSSI), ID: \(peripheralID))")
            self.centralManager?.stopScan()
            self.peripheral = peripheral
            peripheral.delegate = self
            self.state = .connecting
            self.centralManager?.connect(peripheral, options: nil)
        }
    }

    nonisolated func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        MainActor.assumeIsolated {
            AppLogger.ble.info("Connected to \(peripheral.name ?? "unknown")")

            let peripheralID = peripheral.identifier.uuidString
            if self.trustedPeripheralID.isEmpty {
                self.trustedPeripheralID = peripheralID
                self.onTrustedPeripheral?(peripheralID)
                AppLogger.ble.info("Trusted peripheral saved: \(peripheralID)")
            }

            peripheral.discoverServices([BLEConstants.serviceUUID])

            let mtu = peripheral.maximumWriteValueLength(for: .withResponse)
            AppLogger.ble.info("Negotiated MTU: \(mtu)")
        }
    }

    nonisolated func centralManager(
        _ central: CBCentralManager,
        didDisconnectPeripheral peripheral: CBPeripheral,
        error: (any Error)?
    ) {
        MainActor.assumeIsolated {
            AppLogger.ble.warning("Disconnected: \(error?.localizedDescription ?? "clean")")

            // If we were mid-recording, save whatever audio we have
            if self.isReceivingAudio && !self.pcmBuffer.isEmpty {
                AppLogger.ble.info("Saving audio from interrupted recording")
                self.finishReceivingAudio()
            }

            self.peripheral = nil
            self.audioTXChar = nil
            self.commandRXChar = nil
            self.isReceivingAudio = false
            self.pcmBuffer = Data()
            self.state = .disconnected

            self.scheduleReconnect()
        }
    }

    nonisolated func centralManager(
        _ central: CBCentralManager,
        didFailToConnect peripheral: CBPeripheral,
        error: (any Error)?
    ) {
        MainActor.assumeIsolated {
            AppLogger.ble.error("Failed to connect: \(error?.localizedDescription ?? "unknown")")
            self.state = .error("Connection failed")
            self.scheduleReconnect()
        }
    }
}

// MARK: - CBPeripheralDelegate

extension BLEMicManager: CBPeripheralDelegate {

    nonisolated func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: (any Error)?) {
        MainActor.assumeIsolated {
            if let error {
                AppLogger.ble.error("Service discovery failed: \(error.localizedDescription)")
                return
            }
            guard let service = peripheral.services?.first(where: { $0.uuid == BLEConstants.serviceUUID }) else {
                AppLogger.ble.error("WearableMic service not found")
                return
            }
            peripheral.discoverCharacteristics(
                [BLEConstants.audioTXUUID, BLEConstants.commandRXUUID],
                for: service
            )
        }
    }

    nonisolated func peripheral(
        _ peripheral: CBPeripheral,
        didDiscoverCharacteristicsFor service: CBService,
        error: (any Error)?
    ) {
        MainActor.assumeIsolated {
            if let error {
                AppLogger.ble.error("Characteristic discovery failed: \(error.localizedDescription)")
                return
            }
            guard let characteristics = service.characteristics else { return }

            for char in characteristics {
                switch char.uuid {
                case BLEConstants.audioTXUUID:
                    self.audioTXChar = char
                    peripheral.setNotifyValue(true, for: char)
                    AppLogger.ble.info("Subscribed to Audio TX notifications")
                case BLEConstants.commandRXUUID:
                    self.commandRXChar = char
                    AppLogger.ble.info("Command RX characteristic ready")
                default:
                    break
                }
            }

            if self.audioTXChar != nil && self.commandRXChar != nil {
                self.state = .connected
                AppLogger.ble.info("WearableMic ready")
            }
        }
    }

    nonisolated func peripheral(
        _ peripheral: CBPeripheral,
        didUpdateValueFor characteristic: CBCharacteristic,
        error: (any Error)?
    ) {
        MainActor.assumeIsolated {
            if let error {
                AppLogger.ble.error("Notification error: \(error.localizedDescription)")
                return
            }
            guard characteristic.uuid == BLEConstants.audioTXUUID,
                  let data = characteristic.value, !data.isEmpty else { return }

            self.handleAudioData(data)
        }
    }

    nonisolated func peripheral(
        _ peripheral: CBPeripheral,
        didWriteValueFor characteristic: CBCharacteristic,
        error: (any Error)?
    ) {
        if let error {
            MainActor.assumeIsolated {
                AppLogger.ble.error("Write failed: \(error.localizedDescription)")
            }
        }
    }
}
