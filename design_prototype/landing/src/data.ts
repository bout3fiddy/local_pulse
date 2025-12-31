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
  description?: string;
  time?: string;
  price?: string;
  address?: string;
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
  image: 'https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?w=800&h=1200&fit=crop',
};

export const featuredEvents: EventData[] = [
  {
    id: 'featured-1',
    title: 'Nacht Der Nacht: New Year Edition',
    venue: 'OT301',
    city: 'Amsterdam',
    date: 'FRI, JAN 3',
    month: 'Jan',
    day: '03',
    type: 'Techno',
    performers: ['DJ Stingray', 'Helena Hauff', 'Umfang'],
    image: 'https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?w=800&h=1200&fit=crop',
  },
  {
    id: 'featured-2',
    title: 'Warehouse Sessions: Volume XII',
    venue: 'Lofi',
    city: 'Amsterdam',
    date: 'SAT, JAN 4',
    month: 'Jan',
    day: '04',
    type: 'House',
    performers: ['Palms Trax', 'Young Marco', 'Hunee'],
    image: 'https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=800&h=1200&fit=crop',
  },
  {
    id: 'featured-3',
    title: 'Dekmantel Soundsystem',
    venue: 'Shelter',
    city: 'Amsterdam',
    date: 'FRI, JAN 10',
    month: 'Jan',
    day: '10',
    type: 'Techno',
    performers: ['Objekt', 'Call Super', 'Avalon Emerson'],
    image: 'https://images.unsplash.com/photo-1429962714451-bb934ecdc4ec?w=800&h=1200&fit=crop',
  },
  {
    id: 'featured-4',
    title: 'Jazz & Beyond: Late Night',
    venue: 'Bimhuis',
    city: 'Amsterdam',
    date: 'SAT, JAN 11',
    month: 'Jan',
    day: '11',
    type: 'Jazz',
    performers: ['Makaya McCraven', 'Shabaka Hutchings'],
    image: 'https://images.unsplash.com/photo-1415201364774-f6f0bb35f28f?w=800&h=1200&fit=crop',
  },
];

export const events: EventData[] = [
  {
    id: '1',
    title: 'Resonance: Deep Frequencies',
    venue: 'Shelter',
    city: 'Amsterdam',
    date: 'Sat, Jan 4',
    month: 'Jan',
    day: '04',
    type: 'Techno',
    performers: ['Blawan', 'Dax J', 'SPFDJ'],
    description: 'Descend into the depths of Shelter for a night of relentless, hypnotic techno. Three heavyweights deliver six hours of pure sonic devastation.',
    time: '23:00 - 07:00',
    price: '€20 - €25',
    address: 'Overhoeksplein 3, Amsterdam',
    image: 'https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=600&h=900&fit=crop',
  },
  {
    id: '2',
    title: 'Jazz Nights: Winter Sessions',
    venue: 'Bird',
    city: 'Rotterdam',
    date: 'Sun, Jan 5',
    month: 'Jan',
    day: '05',
    type: 'Jazz',
    performers: ['Jazzmeia Horn', 'Christian Scott'],
    description: 'An intimate evening of contemporary jazz featuring two of the genre\'s most innovative voices. Expect boundary-pushing compositions and virtuosic improvisation.',
    time: '20:00 - 00:00',
    price: '€18 - €22',
    address: 'Raampoortstraat 26, Rotterdam',
    image: 'https://images.unsplash.com/photo-1511192336575-5a79af67a629?w=600&h=900&fit=crop',
  },
  {
    id: '3',
    title: 'Drift: Ambient Explorations',
    venue: 'Ekko',
    city: 'Utrecht',
    date: 'Fri, Jan 10',
    month: 'Jan',
    day: '10',
    type: 'Ambient',
    performers: ['Grouper', 'Kali Malone'],
    description: 'A transcendent evening of drone, ambient, and experimental sound. Let the waves of sound wash over you in Ekko\'s intimate setting.',
    time: '21:00 - 01:00',
    price: '€15',
    address: 'Bemuurde Weerd WZ 3, Utrecht',
    image: 'https://images.unsplash.com/photo-1504680177321-2e6a879aac86?w=600&h=900&fit=crop',
  },
  {
    id: '4',
    title: 'Bass Weight: Heavy Rotation',
    venue: 'Paard',
    city: 'The Hague',
    date: 'Sat, Jan 11',
    month: 'Jan',
    day: '11',
    type: 'DnB',
    performers: ['Calibre', 'DRS', 'Ivy Lab'],
    description: 'The heaviest bass music night in the Netherlands returns. From liquid rollers to face-melting neurofunk, this one\'s for the headz.',
    time: '22:00 - 05:00',
    price: '€17.50',
    address: 'Prinsegracht 12, The Hague',
    image: 'https://images.unsplash.com/photo-1516450360452-9312f5e86fc7?w=600&h=900&fit=crop',
  },
  {
    id: '5',
    title: 'Afterhours: Sunday Sessions',
    venue: 'De School',
    city: 'Amsterdam',
    date: 'Sun, Jan 12',
    month: 'Jan',
    day: '12',
    type: 'House',
    performers: ['Job Jobse', 'Carista', 'Antal'],
    description: 'The Sunday session that stretches into Monday. Deep house, disco edits, and the kind of energy that only happens when the sun comes up.',
    time: '06:00 - 14:00',
    price: '€12',
    address: 'Doctor Jan van Breemenstraat 1, Amsterdam',
    image: 'https://images.unsplash.com/photo-1518609878373-06d740f60d8b?w=600&h=900&fit=crop',
  },
  {
    id: '6',
    title: 'Neon Dreams: Synthwave Night',
    venue: 'Effenaar',
    city: 'Eindhoven',
    date: 'Fri, Jan 17',
    month: 'Jan',
    day: '17',
    type: 'Synth',
    performers: ['Perturbator', 'Carpenter Brut'],
    description: 'Step into a neon-drenched world of retro-futurism. Two synthwave legends bring their intense live shows to Eindhoven.',
    time: '20:00 - 01:00',
    price: '€25 - €30',
    address: 'Dommelstraat 2, Eindhoven',
    image: 'https://images.unsplash.com/photo-1504704911898-68304a7d2807?w=600&h=900&fit=crop',
  },
  {
    id: '7',
    title: 'Concrete Jungle',
    venue: 'Radion',
    city: 'Amsterdam',
    date: 'Sat, Jan 18',
    month: 'Jan',
    day: '18',
    type: 'Techno',
    performers: ['I Hate Models', 'VTSS', 'Hector Oaks'],
    description: 'Industrial techno at its finest. The concrete walls of Radion will shake as three of the scene\'s most uncompromising artists take control.',
    time: '23:00 - 08:00',
    price: '€22.50',
    address: 'Louwesweg 1, Amsterdam',
    image: 'https://images.unsplash.com/photo-1459749411175-04bf5292ceea?w=600&h=900&fit=crop',
  },
  {
    id: '8',
    title: 'Soul Kitchen',
    venue: 'Paradiso',
    city: 'Amsterdam',
    date: 'Sun, Jan 19',
    month: 'Jan',
    day: '19',
    type: 'Soul',
    performers: ['Cleo Sol', 'Jordan Rakei'],
    description: 'An evening of neo-soul and R&B in the iconic Paradiso. Two vocalists at the height of their powers deliver a night of pure emotion.',
    time: '19:30 - 23:00',
    price: '€35 - €42',
    address: 'Weteringsschans 6, Amsterdam',
    image: 'https://images.unsplash.com/photo-1499364615650-ec38552f4f34?w=600&h=900&fit=crop',
  },
  {
    id: '9',
    title: 'Warehouse Protocol',
    venue: 'Loods 6',
    city: 'Amsterdam',
    date: 'Fri, Jan 24',
    month: 'Jan',
    day: '24',
    type: 'Techno',
    performers: ['Paula Temple', 'Rebekah', 'Clouds'],
    description: 'Raw warehouse techno in a raw warehouse space. No frills, no VIP, just sound system and concrete.',
    time: '23:00 - 07:00',
    price: '€18',
    address: 'KNSM-laan 143, Amsterdam',
    image: 'https://images.unsplash.com/photo-1492684223066-81342ee5ff30?w=600&h=900&fit=crop',
  },
  {
    id: '10',
    title: 'Vinyl Only: Disco Edition',
    venue: 'Claire',
    city: 'Amsterdam',
    date: 'Sat, Jan 25',
    month: 'Jan',
    day: '25',
    type: 'Disco',
    performers: ['Awesome Tapes From Africa', 'Antal'],
    description: 'Rare grooves and obscure disco cuts, all played from original vinyl. A crate digger\'s paradise.',
    time: '22:00 - 04:00',
    price: '€15',
    address: 'Rembrandtplein 17, Amsterdam',
    image: 'https://images.unsplash.com/photo-1574391884720-bbc3740c59d1?w=600&h=900&fit=crop',
  },
  {
    id: '11',
    title: 'Future Sound of Jazz',
    venue: 'LantarenVenster',
    city: 'Rotterdam',
    date: 'Sun, Jan 26',
    month: 'Jan',
    day: '26',
    type: 'Jazz',
    performers: ['Sons of Kemet', 'Nubya Garcia'],
    description: 'The UK jazz renaissance comes to Rotterdam. Expect Afrobeat rhythms, Caribbean influences, and genre-defying improvisation.',
    time: '20:00 - 23:30',
    price: '€28',
    address: 'Otto Reuchlinweg 996, Rotterdam',
    image: 'https://images.unsplash.com/photo-1514320291840-2e0a9bf2a9ae?w=600&h=900&fit=crop',
  },
  {
    id: '12',
    title: 'Breakbeat Science',
    venue: 'Basis',
    city: 'Utrecht',
    date: 'Fri, Jan 31',
    month: 'Jan',
    day: '31',
    type: 'Breaks',
    performers: ['Sherelle', 'Tim Reaper', 'Special Request'],
    description: 'Jungle, breakbeat, and UK bass music collide. Fast BPMs and heavy bass guaranteed.',
    time: '23:00 - 06:00',
    price: '€16',
    address: 'Rotsoord 1, Utrecht',
    image: 'https://images.unsplash.com/photo-1524368535928-5b5e00ddc76b?w=600&h=900&fit=crop',
  },
  {
    id: '13',
    title: 'Midnight Express',
    venue: 'Bret',
    city: 'Amsterdam',
    date: 'Sat, Feb 1',
    month: 'Feb',
    day: '01',
    type: 'House',
    performers: ['Kerri Chandler', 'Louie Vega'],
    description: 'Two absolute legends of house music. Classic garage, soulful house, and timeless grooves from the masters.',
    time: '23:00 - 07:00',
    price: '€30',
    address: 'Orlyplein 76, Amsterdam',
    image: 'https://images.unsplash.com/photo-1549834125-82d3c48159a3?w=600&h=900&fit=crop',
  },
  {
    id: '14',
    title: 'Drone Zone',
    venue: 'WORM',
    city: 'Rotterdam',
    date: 'Sun, Feb 2',
    month: 'Feb',
    day: '02',
    type: 'Ambient',
    performers: ['Sunn O)))', 'Earth'],
    description: 'An evening of monolithic drone and doom. Bring earplugs. Feel the vibrations in your chest.',
    time: '19:00 - 23:00',
    price: '€25',
    address: 'Boomgaardsstraat 71, Rotterdam',
    image: 'https://images.unsplash.com/photo-1506157786151-b8491531f063?w=600&h=900&fit=crop',
  },
  {
    id: '15',
    title: 'Acid Test',
    venue: 'Garage Noord',
    city: 'Amsterdam',
    date: 'Fri, Feb 7',
    month: 'Feb',
    day: '07',
    type: 'Acid',
    performers: ['DJ Pierre', 'Tin Man', 'Posthuman'],
    description: 'The 303 is king. A night dedicated to acid house, acid techno, and everything in between.',
    time: '23:00 - 06:00',
    price: '€18',
    address: 'Gedempt Hamerkanaal 231, Amsterdam',
    image: 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=600&h=900&fit=crop',
  },
  {
    id: '16',
    title: 'World Music Festival',
    venue: 'TivoliVredenburg',
    city: 'Utrecht',
    date: 'Sat, Feb 8',
    month: 'Feb',
    day: '08',
    type: 'World',
    performers: ['Mdou Moctar', 'Tinariwen'],
    description: 'Desert blues and psychedelic Tuareg rock. A rare chance to see these legendary Saharan musicians.',
    time: '20:00 - 00:00',
    price: '€32',
    address: 'Vredenburgkade 11, Utrecht',
    image: 'https://images.unsplash.com/photo-1533174072545-7a4b6ad7a6c3?w=600&h=900&fit=crop',
  },
  {
    id: '17',
    title: 'Dubstep Dimensions',
    venue: 'Melkweg',
    city: 'Amsterdam',
    date: 'Sun, Feb 9',
    month: 'Feb',
    day: '09',
    type: 'Dubstep',
    performers: ['Mala', 'Kode9', 'Pinch'],
    description: 'Deep dubstep from the pioneers. Proper sound system music with weight and space.',
    time: '22:00 - 04:00',
    price: '€20',
    address: 'Lijnbaansgracht 234a, Amsterdam',
    image: 'https://images.unsplash.com/photo-1470225620780-dba8ba36b745?w=600&h=900&fit=crop',
  },
  {
    id: '18',
    title: 'Indie Dance Night',
    venue: 'Doornroosje',
    city: 'Nijmegen',
    date: 'Fri, Feb 14',
    month: 'Feb',
    day: '14',
    type: 'Indie',
    performers: ['Hot Chip DJ Set', 'LCD Soundsystem DJ Set'],
    description: 'Valentine\'s Day gets weird. Dance-punk, indie-electronic, and no slow songs allowed.',
    time: '22:00 - 04:00',
    price: '€22',
    address: 'Groenewoudseweg 322, Nijmegen',
    image: 'https://images.unsplash.com/photo-1540039155733-5bb30b53aa14?w=600&h=900&fit=crop',
  },
  {
    id: '19',
    title: 'Minimal Affairs',
    venue: 'De Marktkantine',
    city: 'Amsterdam',
    date: 'Sat, Feb 15',
    month: 'Feb',
    day: '15',
    type: 'Minimal',
    performers: ['Ricardo Villalobos', 'Zip', 'Sonja Moonear'],
    description: 'Hypnotic minimal techno and microhouse. Twelve hours of intricate, evolving soundscapes.',
    time: '22:00 - 10:00',
    price: '€28',
    address: 'Jan van Galenstraat 6, Amsterdam',
    image: 'https://images.unsplash.com/photo-1508854710579-5cecc3a9ff17?w=600&h=900&fit=crop',
  },
  {
    id: '20',
    title: 'Funk & Soul Revue',
    venue: 'Patronaat',
    city: 'Haarlem',
    date: 'Sun, Feb 16',
    month: 'Feb',
    day: '16',
    type: 'Funk',
    performers: ['Vulfpeck', 'Cory Wong'],
    description: 'Get your funk on with the tightest rhythm section in modern music. Pure groove from start to finish.',
    time: '20:00 - 23:30',
    price: '€35',
    address: 'Zijlsingel 2, Haarlem',
    image: 'https://images.unsplash.com/photo-1501386761578-eac5c94b800a?w=600&h=900&fit=crop',
  },
  {
    id: '21',
    title: 'Goa Trance Revival',
    venue: 'Noorderlicht',
    city: 'Amsterdam',
    date: 'Fri, Feb 21',
    month: 'Feb',
    day: '21',
    type: 'Trance',
    performers: ['Astral Projection', 'Infected Mushroom'],
    description: 'Classic psytrance and Goa from the originators. Expect lasers, visuals, and a journey.',
    time: '22:00 - 08:00',
    price: '€25',
    address: 'NDSM-Plein 102, Amsterdam',
    image: 'https://images.unsplash.com/photo-1446057032654-9d8885db76c6?w=600&h=900&fit=crop',
  },
  {
    id: '22',
    title: 'Hip-Hop Classics',
    venue: 'Paradiso',
    city: 'Amsterdam',
    date: 'Sat, Feb 22',
    month: 'Feb',
    day: '22',
    type: 'Hip-Hop',
    performers: ['DJ Premier', 'Pete Rock'],
    description: 'Two of hip-hop\'s greatest producers go back to back. Boom bap beats and classic cuts all night.',
    time: '22:00 - 04:00',
    price: '€30',
    address: 'Weteringsschans 6, Amsterdam',
    image: 'https://images.unsplash.com/photo-1547355253-ff0740f6e8c1?w=600&h=900&fit=crop',
  },
  {
    id: '23',
    title: 'Electronic Odyssey',
    venue: 'Muziekgebouw',
    city: 'Amsterdam',
    date: 'Sun, Feb 23',
    month: 'Feb',
    day: '23',
    type: 'Electronic',
    performers: ['Nils Frahm', 'Olafur Arnalds'],
    description: 'Neo-classical meets electronic in a seated performance. Intimate, immersive, unforgettable.',
    time: '20:00 - 22:30',
    price: '€45',
    address: 'Piet Heinkade 1, Amsterdam',
    image: 'https://images.unsplash.com/photo-1563841930606-67e2bce48b78?w=600&h=900&fit=crop',
  },
  {
    id: '24',
    title: 'Garage Nation',
    venue: 'Club NYX',
    city: 'Amsterdam',
    date: 'Fri, Feb 28',
    month: 'Feb',
    day: '28',
    type: 'Garage',
    performers: ['El-B', 'Zed Bias', 'MJ Cole'],
    description: 'UK garage royalty descends on Amsterdam. Two-step, 4x4, and bassline pressure.',
    time: '23:00 - 05:00',
    price: '€18',
    address: 'Reguliersdwarsstraat 42, Amsterdam',
    image: 'https://images.unsplash.com/photo-1485120750507-a3bf477acd63?w=600&h=900&fit=crop',
  },
];

const uniqueTypes = [...new Set(events.map(e => e.type))].sort();
const uniqueCities = [...new Set(events.map(e => e.city))].sort();

export const typeFilters = ['All Types', ...uniqueTypes];
export const cityFilters = ['All Cities', ...uniqueCities];
export const filterOptions = ['All', ...uniqueTypes.slice(0, 4), 'Amsterdam'];

// Mock Pulse Script Examples - These demonstrate how event information
// is formatted in the Pulse Script markdown format
export const pulseScriptExamples = [
  {
    id: 'ps-1',
    title: 'Techno Night Format',
    description: 'Deep warehouse techno event with full artist lineup',
    markdown: `# Resonance: Deep Frequencies

A relentless night of hypnotic, industrial techno descending into the depths of Shelter.

## Details

- **Date:** Saturday, January 4th 2025
- **Time:** 23:00 - 07:00
- **Venue:** [Shelter](@venue), Overhoeksplein 3, Amsterdam
- **Price:** €20 - €25

## Lineup

1. [Blawan](@performer)
2. [Dax J](@performer)
3. [SPFDJ](@performer)

## Vibe

- **Genre:** Techno, Industrial, Warehouse
- **Mood:** Dark, Hypnotic, Relentless

[Get Tickets](https://example.com/tickets)`,
  },
  {
    id: 'ps-2',
    title: 'Jazz Evening Format',
    description: 'Contemporary jazz showcase with detailed artist info',
    markdown: `# Jazz Nights: Winter Sessions

An intimate evening of contemporary jazz featuring two of the genre's most innovative voices.

## Details

- **Date:** Sunday, January 5th 2025
- **Time:** 20:00 - 00:00
- **Venue:** [Bird](@venue), Raampoortstraat 26, Rotterdam
- **Price:** €18 - €22

## Artists

1. [Jazzmeia Horn](@performer)
2. [Christian Scott](@performer)

## Vibe

- **Genre:** Jazz, Neo-Soul, Avant-Garde
- **Mood:** Intimate, Virtuosic, Boundary-pushing

[RSVP Now](https://example.com/rsvp)`,
  },
  {
    id: 'ps-3',
    title: 'Festival Format',
    description: 'Multi-day festival with stages and schedule',
    markdown: `# Dekmantel Festival 2025

The annual gathering of electronic music's finest minds returns to Amsterdamse Bos.

## Schedule

- **Day 1:** Friday, August 1st
- **Day 2:** Saturday, August 2nd
- **Day 3:** Sunday, August 3rd

## Details

- **Location:** Amsterdamse Bos, Amsterdam
- **Time:** 12:00 - 23:00 daily
- **Price:** €189 (weekend pass)

## Vibe

- **Genre:** House, Techno, Experimental, Ambient
- **Type:** Festival
- **Mood:** Eclectic, Community, Discovery

[Buy Festival Pass](https://example.com/festival)`,
  },
];
