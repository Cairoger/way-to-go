// Plot the trip’s places on a Leaflet map and keep navigation links available if tiles fail.
'use client';

import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { LatLngBounds, Map as LeafletMap, Marker } from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { ExternalLink, Navigation } from 'lucide-react';
import { CategoryIcon, categories, mapLink, type Place, type TripDay } from './plannerTypes';

const colors = {
  place: '#228264',
  food: '#b65524',
  transit: '#43649c',
  stay: '#86579a',
  flight: '#34778f',
  custom: '#74654b',
};

type Point = Place & { latitude: number; longitude: number };
type Coordinate = [number, number];
type Pin = { place: Point; marker: Marker };

function located(place: Place): place is Point {
  return place.latitude !== null && place.longitude !== null;
}

const PlaceList = memo(function PlaceList({
  places,
  locate,
}: {
  places: Place[];
  locate(point: Coordinate): void;
}) {
  return (
    <div className="wp-map-list">
      {places.map((place) => (
        <div key={place.id} className="wp-map-line">
          <span className={`wp-symbol wp-${place.category}`}>
            <CategoryIcon type={place.category} />
          </span>
          <div>
            <strong>{place.name}</strong>
            <small>
              {place.address ||
                [place.city, place.country].filter(Boolean).join(' · ') ||
                categories[place.category]}
            </small>
          </div>
          {located(place) && (
            <button
              type="button"
              className="wp-text"
              onClick={() => locate([place.latitude, place.longitude])}
            >
              定位
            </button>
          )}
          <a
            className="wp-text"
            href={mapLink(place)}
            target="_blank"
            rel="noreferrer"
            aria-label={`在 Google Maps 搜尋${place.name}`}
          >
            <ExternalLink size={16} />
          </a>
          <a
            className="wp-text"
            href={mapLink(place, true)}
            target="_blank"
            rel="noreferrer"
            aria-label={`導航至${place.name}`}
          >
            <Navigation size={16} />
          </a>
        </div>
      ))}
    </div>
  );
});

export default function PlannerMap({ places, days }: { places: Place[]; days: TripDay[] }) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const fitted = useRef<LatLngBounds | null>(null);
  const pins = useRef(new Map<string, Pin>());
  const [leaflet, setLeaflet] = useState<typeof import('leaflet') | null>(null);
  const [tileError, setTileError] = useState(false);
  const [routeDay, setRouteDay] = useState('');
  const locate = useCallback((point: Coordinate) => map.current?.setView(point, 15), []);
  const points = useMemo(() => places.filter(located), [places]);
  const coords = useMemo(
    () => new Map(points.map((p) => [p.id, [p.latitude, p.longitude] as Coordinate])),
    [points],
  );
  const ordered = useMemo(() => {
    const path: Coordinate[] = [];
    const day = days.find((d) => d.id === routeDay);
    for (const item of day?.items ?? []) {
      const point = item.place_id && coords.get(item.place_id);
      if (point) path.push(point);
    }
    return path;
  }, [coords, days, routeDay]);

  // Keep the tile layer and viewport alive while switching days and receiving edits.
  useEffect(() => {
    let cancelled = false;
    const markers = pins.current;
    void import('leaflet')
      .then((L) => {
        if (cancelled || !host.current) return;
        const instance = L.map(host.current, { scrollWheelZoom: false });
        map.current = instance;
        const tiles =
          process.env.NEXT_PUBLIC_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
        L.tileLayer(tiles, {
          maxZoom: 19,
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
        })
          .on('tileerror', () => !cancelled && setTileError(true))
          .addTo(instance);
        setLeaflet(L);
      })
      .catch(() => !cancelled && setTileError(true));
    return () => {
      cancelled = true;
      markers.clear();
      fitted.current = null;
      map.current?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!leaflet || !instance) return;
    for (const [id, pin] of pins.current) {
      if (!coords.has(id)) {
        pin.marker.remove();
        pins.current.delete(id);
      }
    }
    for (const place of points) {
      const { id, name, category, latitude, longitude } = place;
      const old = pins.current.get(id);
      if (old && old.place.category === category && old.place.name === name) {
        if (old.place.latitude !== latitude || old.place.longitude !== longitude) {
          old.marker.setLatLng([latitude, longitude]);
          pins.current.set(id, { place, marker: old.marker });
        }
        continue;
      }
      old?.marker.remove();
      const label = document.createElement('span');
      label.textContent = `${categories[category]} · ${name}`;
      const icon = leaflet.divIcon({
        className: 'wp-pin-wrap',
        iconSize: [28, 28],
        iconAnchor: [14, 14],
        html: `<span class="wp-pin" style="background:${colors[category]}">${categories[category].slice(0, 1)}</span>`,
      });
      const marker = leaflet
        .marker([latitude, longitude], { icon, alt: name })
        .addTo(instance)
        .bindPopup(label);
      pins.current.set(id, { place, marker });
    }
  }, [leaflet, points, coords]);

  // Only refit for changed coordinates. A lock or nickname update should not undo a pan.
  useEffect(() => {
    const instance = map.current;
    if (!leaflet || !instance) return;
    const bounds = leaflet.latLngBounds(ordered.length ? ordered : Array.from(coords.values()));
    if (bounds.isValid()) {
      if (fitted.current?.isValid() && bounds.equals(fitted.current)) return;
      instance.fitBounds(bounds, { padding: [38, 38], maxZoom: 15 });
    } else if (!fitted.current || fitted.current.isValid()) {
      instance.setView([23.7, 120.96], 7);
    }
    fitted.current = bounds;
  }, [leaflet, ordered, coords]);

  useEffect(() => {
    if (!leaflet || !map.current || ordered.length < 2) return;
    const line = leaflet
      .polyline(ordered, { color: '#316b53', weight: 3, dashArray: '6 8' })
      .addTo(map.current);
    return () => {
      line.remove();
    };
  }, [leaflet, ordered]);

  return (
    <div className="wp-map-panel">
      <label className="wp-filter wp-map-route">
        行程序列連線
        <select value={routeDay} onChange={(e) => setRouteDay(e.target.value)}>
          <option value="">只顯示地點</option>
          {days.map((day) => (
            <option key={day.id} value={day.id}>
              Day {day.day_number} · 景點順序
            </option>
          ))}
        </select>
      </label>
      <p className="wp-hint">自動規劃道路路線：付費功能開發中。可使用景點旁的免費導航。</p>
      {routeDay && (
        <p className="wp-hint">
          {ordered.length >= 2
            ? '虛線依行程順序連接地點，實際道路請參考導航。'
            : '當天需要兩個以上有座標的地點才能連線。'}
        </p>
      )}
      <div ref={host} className="wp-map" aria-label="旅程景點地圖" />
      {tileError && (
        <p className="wp-notice" role="status">
          底圖暫時無法載入。可使用下方景點地址及導航連結。
        </p>
      )}
      {points.length < places.length && (
        <p className="wp-hint">{places.length - points.length} 個景點尚未填寫座標。</p>
      )}
      <PlaceList places={places} locate={locate} />
      {!places.length && <p className="wp-hint">新增候選景點並填寫座標，即可在地圖上查看位置。</p>}
    </div>
  );
}
