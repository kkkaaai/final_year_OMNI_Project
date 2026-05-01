import AppKit
import CoreLocation
import Foundation

/// Collector #4 — Location context tracking.
///
/// Targets: NEW → Passive → Location/context (#5)
/// Category: Real-time (monitors significant location changes)
///
/// Uses CoreLocation to track where the user is. Reverse geocodes coordinates
/// to place names. Only captures when location changes significantly (100m+).
/// Respects ambient settings — only runs when location tracking is enabled.
@MainActor
final class LocationCollector: NSObject, MemoryCollector, CLLocationManagerDelegate {

    let id = "location"
    let displayName = "Location Tracking"
    let targetMemoryTypes: [MemoryTargetType] = [.locationContext]
    let category: CollectorCategory = .realTime

    private(set) var isActive = false

    private weak var manager: CollectorManager?
    private let locationManager = CLLocationManager()
    private let geocoder = CLGeocoder()

    /// Minimum distance in meters before reporting a new location.
    var minDistance: CLLocationDistance = 100

    /// Last reported location to avoid duplicates.
    private var lastLocation: CLLocation?
    private var lastPlaceName: String?

    init(manager: CollectorManager) {
        self.manager = manager
        super.init()
        locationManager.delegate = self
        locationManager.desiredAccuracy = kCLLocationAccuracyHundredMeters
        locationManager.distanceFilter = minDistance
    }

    func start() async {
        let enabled = UserDefaults.standard.bool(forKey: "ambient.location")
        guard enabled else {
            AppLogger.general.info("Location tracking disabled in ambient settings")
            isActive = false
            return
        }

        locationManager.requestAlwaysAuthorization()
        locationManager.startUpdatingLocation()
        isActive = true
        AppLogger.general.info("Location tracking started")
    }

    func stop() async {
        locationManager.stopUpdatingLocation()
        isActive = false
    }

    /// Re-check settings and restart/stop accordingly.
    func refreshFromSettings() async {
        let enabled = UserDefaults.standard.bool(forKey: "ambient.location")
        if enabled && !isActive {
            await start()
        } else if !enabled && isActive {
            await stop()
        }
    }

    // MARK: - CLLocationManagerDelegate

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let location = locations.last else { return }

        Task { @MainActor in
            await self.handleLocationUpdate(location)
        }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        Task { @MainActor in
            AppLogger.general.error("Location error: \(error.localizedDescription)")
        }
    }

    // MARK: - Location Processing

    private func handleLocationUpdate(_ location: CLLocation) async {
        // Check if we've moved enough
        if let last = lastLocation {
            let distance = location.distance(from: last)
            if distance < minDistance { return }
        }
        lastLocation = location

        // Re-check setting
        guard UserDefaults.standard.bool(forKey: "ambient.location") else {
            await stop()
            return
        }

        // Reverse geocode
        let placeName = await reverseGeocode(location)

        // Skip if same place as last time
        if placeName == lastPlaceName { return }
        lastPlaceName = placeName

        let content = placeName ?? "(\(location.coordinate.latitude), \(location.coordinate.longitude))"

        let output = CollectorOutput(
            content: "Location: \(content)",
            source: .api,
            metadata: CollectorMetadata(
                appContext: "CoreLocation",
                confidence: 0.8,
                userConfirmed: false
            )
        )

        await manager?.emit(output)
        AppLogger.general.info("Location captured: \(content)")
    }

    private func reverseGeocode(_ location: CLLocation) async -> String? {
        do {
            let placemarks = try await geocoder.reverseGeocodeLocation(location)
            guard let place = placemarks.first else { return nil }

            var parts: [String] = []
            if let name = place.name { parts.append(name) }
            if let locality = place.locality { parts.append(locality) }
            if let area = place.administrativeArea { parts.append(area) }

            return parts.isEmpty ? nil : parts.joined(separator: ", ")
        } catch {
            AppLogger.general.error("Geocoding failed: \(error)")
            return nil
        }
    }
}
