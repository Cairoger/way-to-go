// Each number identifies the current read of one resource in the open trip.
export const initialVersions = {
  metadata: 0,
  days: 0,
  places: 0,
  polls: 0,
  comments: 0,
  tasks: 0,
  bookings: 0,
  dates: 0,
  finance: 0,
  files: 0,
};
type Versions = typeof initialVersions;
type Resource = keyof Versions;
const all = Object.keys(initialVersions) as Resource[];

function affected(type: string): Resource[] {
  switch (type.split('.')[0]) {
    case 'day':
      return ['days', 'metadata'];
    case 'item':
      return ['days', 'files'];
    case 'candidate':
      return ['places', 'metadata'];
    case 'place':
      // Changing a place's duration or removing it also affects scheduled activities.
      return type === 'place.created' ? ['places', 'metadata'] : ['places', 'days', 'metadata'];
    case 'locks':
      if (type === 'locks.item') return ['days'];
      if (type === 'locks.place') return ['places'];
      return ['days', 'places'];
    case 'poll':
      return type === 'poll.adopted' ? ['polls', 'days'] : ['polls'];
    case 'comment':
      return ['comments', 'files'];
    case 'availability':
      return ['dates'];
    case 'booking':
      return ['bookings', 'files'];
    case 'tasks':
      return ['tasks', 'files'];
    case 'files':
      return ['files', 'comments', 'tasks'];
    case 'finance':
      return ['finance', 'files'];
    default:
      // Reconnects, membership and ownership changes can affect every permission.
      return all;
  }
}

export function refreshVersions(previous: Versions, events: string[]) {
  const next = { ...previous };
  for (const key of new Set(events.flatMap(affected))) next[key]++;
  return next;
}
