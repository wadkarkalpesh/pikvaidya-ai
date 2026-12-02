/**
 * PikVaidya AI — Live GPS Connectivity & Nearest-District Resolver
 * =================================================================
 * Streams high-accuracy browser Geolocation (`watchPosition`) updates
 * and resolves the nearest Maharashtra agricultural district centroid.
 */

function toRad(deg) {
  return (deg * Math.PI) / 180;
}

/**
 * Computes Haversine distance in kilometers between two WGS84 coordinates.
 */
export function haversineDistanceKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) *
    Math.sin(dLon / 2) * Math.sin(dLon / 2);
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

/**
 * Finds the nearest Maharashtra district from `/api/v1/weather/locations`.
 */
export function findNearestDistrict(lat, lon, districtsList = []) {
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || !Array.isArray(districtsList) || districtsList.length === 0) {
    return null;
  }
  let best = null;
  let bestDist = Infinity;
  for (const d of districtsList) {
    if (!Number.isFinite(d.latitude) || !Number.isFinite(d.longitude)) continue;
    const km = haversineDistanceKm(lat, lon, d.latitude, d.longitude);
    if (km < bestDist) {
      bestDist = km;
      best = { ...d, distanceKm: Math.round(km * 10) / 10 };
    }
  }
  return best;
}

/**
 * Starts continuous live GPS tracking using `navigator.geolocation.watchPosition`.
 * Returns the numeric watchId (or null if unsupported).
 */
export function startLiveGpsWatch({ onPosition, onError }) {
  if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
    if (onError) onError({ code: 0, message: 'Geolocation not supported' });
    return null;
  }

  return navigator.geolocation.watchPosition(
    (pos) => {
      if (onPosition) {
        onPosition({
          lat: Math.round(pos.coords.latitude * 10000) / 10000,
          lon: Math.round(pos.coords.longitude * 10000) / 10000,
          accuracy: pos.coords.accuracy ? Math.round(pos.coords.accuracy) : null,
          updatedAt: new Date().toISOString()
        });
      }
    },
    (err) => {
      if (onError) onError(err);
    },
    {
      enableHighAccuracy: true,
      maximumAge: 15000,
      timeout: 15000
    }
  );
}

/**
 * Stops an active `watchPosition` subscription.
 */
export function stopLiveGpsWatch(watchId) {
  if (watchId !== null && watchId !== undefined && typeof navigator !== 'undefined' && 'geolocation' in navigator) {
    navigator.geolocation.clearWatch(watchId);
  }
}
