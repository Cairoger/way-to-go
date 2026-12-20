import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTripList } from './useTripList';
import type { Place, TripDay } from './plannerTypes';
import type { ForecastCache } from './PlannerTools';

export function useTripPlan(
  tripId: string,
  section: string,
  versions: { days: number; places: number },
  invalidate: (event: string) => void,
) {
  const [dayId, setDayId] = useState('');
  const forecasts = useRef<ForecastCache>(new Map());
  const planner = ['plan', 'places', 'map'].includes(section);
  const needsPlaces = planner || section === 'polls' || section === 'tasks';
  const [days] = useTripList<TripDay>(
    `/trips/${tripId}/days`,
    versions.days,
    needsPlaces || section === 'bookings',
  );
  const [places] = useTripList<Place>(`/trips/${tripId}/places`, versions.places, needsPlaces);
  const reload = useCallback(() => invalidate('locks'), [invalidate]);
  const editing = useMemo(
    () =>
      places.rows.some((p) => p.editing_by) ||
      days.rows.some((d) => d.items.some((i) => i.editing_by)),
    [days.rows, places.rows],
  );
  useEffect(() => {
    // A closed browser may leave a lock behind until the lease expires.
    if (!planner || !editing) return;
    const timer = setInterval(reload, 15000);
    return () => clearInterval(timer);
  }, [planner, editing, reload]);
  return useMemo(
    () => ({
      dayId,
      setDayId,
      forecasts,
      days: days.rows,
      places: places.rows,
      loaded: days.version >= 0 && (!needsPlaces || places.version >= 0),
      error: days.error || (needsPlaces ? places.error : ''),
      reload,
    }),
    [dayId, days, places, needsPlaces, reload],
  );
}

export type TripPlan = ReturnType<typeof useTripPlan>;
