export interface EventData {
  id: string;
  title: string;
  venue: string;
  city: string;
  date: string;
  month: string;
  day: string;
  type: string;
  performers?: string[];
  image: string;
}

export const featuredEvent: EventData = {
  id: 'featured-1',
  title: 'Nacht Der Nacht: New Year Edition',
  venue: 'OT301',
  city: 'Amsterdam',
  date: 'FRI, JAN 3',
  month: 'Jan',
  day: '03',
  type: 'Techno',
  performers: ['DJ Stingray', 'Helena Hauff', 'Umfang'],
  image: 'https://images.unsplash.com/photo-1470225620780-dba8ba36b745?w=800&h=1200&fit=crop',
};

export const events: EventData[] = [
  {
    id: '1',
    title: 'Resonance: Deep Frequencies',
    venue: 'Shelter',
    city: 'Amsterdam',
    date: 'Jan 4',
    month: 'Jan',
    day: '04',
    type: 'Techno',
    image: 'https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=600&h=900&fit=crop',
  },
  {
    id: '2',
    title: 'Jazz Nights: Winter Sessions',
    venue: 'Bird',
    city: 'Rotterdam',
    date: 'Jan 5',
    month: 'Jan',
    day: '05',
    type: 'Jazz',
    image: 'https://images.unsplash.com/photo-1415201364774-f6f0bb35f28f?w=600&h=900&fit=crop',
  },
  {
    id: '3',
    title: 'Drift: Ambient Explorations',
    venue: 'Ekko',
    city: 'Utrecht',
    date: 'Jan 10',
    month: 'Jan',
    day: '10',
    type: 'Ambient',
    image: 'https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=600&h=900&fit=crop',
  },
  {
    id: '4',
    title: 'Bass Weight: Heavy Rotation',
    venue: 'Paard',
    city: 'The Hague',
    date: 'Jan 11',
    month: 'Jan',
    day: '11',
    type: 'DnB',
    image: 'https://images.unsplash.com/photo-1563841930606-67e2bce48b78?w=600&h=900&fit=crop',
  },
  {
    id: '5',
    title: 'Afterhours: Sunday Sessions',
    venue: 'De School',
    city: 'Amsterdam',
    date: 'Jan 12',
    month: 'Jan',
    day: '12',
    type: 'House',
    image: 'https://images.unsplash.com/photo-1516450360452-9312f5e86fc7?w=600&h=900&fit=crop',
  },
  {
    id: '6',
    title: 'Neon Dreams: Synthwave Night',
    venue: 'Effenaar',
    city: 'Eindhoven',
    date: 'Jan 17',
    month: 'Jan',
    day: '17',
    type: 'Synth',
    image: 'https://images.unsplash.com/photo-1598387993441-a364f854c3e1?w=600&h=900&fit=crop',
  },
];

export const filterOptions = ['All', 'Techno', 'Jazz', 'House', 'Ambient', 'Amsterdam'];
