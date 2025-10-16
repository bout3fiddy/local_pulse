# De Onderbuik - Frontend

Terminal UI mockups for the De Onderbuik event discovery platform.

## Structure

```
frontend/
├── assets/
│   ├── css/
│   │   └── terminal.css    # Terminal UI theme using Berkeley Mono font
│   └── js/                 # (Future) JavaScript assets
├── event_page.html          # Event detail page mockup
└── README.md               # This file
```

## Design Philosophy

**Terminal UI Aesthetic (TUI)**

- Inspired by retro terminal interfaces and TUI applications
- Monospace font (Berkeley Mono) throughout
- ASCII art and box-drawing characters
- Dark color palette with neon accents
- Maximalist information display in a structured format

## Color Palette

```css
Background:  #0a0e14 (primary), #151922 (secondary), #1f2430 (tertiary)
Foreground:  #e6e1cf (primary), #b8b4a3 (secondary), #707a8c (tertiary)
Accents:
  - Green:   #8bd49c  (success, highlights)
  - Blue:    #59c2ff  (links, info)
  - Yellow:  #ffcb6b  (warnings, titles)
  - Red:     #f07178  (errors, alerts)
  - Purple:  #d4bfff  (special)
  - Cyan:    #95e6cb  (primary accent)
```

## Typography

**Berkeley Mono** - Professional monospace font

- Regular (400)
- Bold (700)
- Italic/Oblique

Located in: `/fonts/250901L8NX359W8L/TX-02-4J26KV9W/`

## Features

### Event Page (`event_page.html`)

✓ Terminal-style header with navigation breadcrumbs
✓ Event information table with date, time, venue, pricing
✓ Genre tags with retro styling and hover effects
✓ **Tag-based information display** (inspired by Headfirst Bristol)
✓ FFO (For Fans Of) tags for artist discovery
✓ Highlight tags instead of bullet lists
✓ Color-coded tag system (purple=FFO, green=highlights, blue=genres, cyan=awards, red=warnings)
✓ Artist cards with full bios and tag-based highlights
✓ Embedded Spotify players for each artist
✓ Social media links (Website, Instagram, Facebook, YouTube, Spotify)
✓ Venue information with Google Places data
✓ Interactive venue type tags
✓ Google Maps embed
✓ Event timeline table
✓ Atmosphere and audience tags
✓ Responsive design for mobile/tablet/desktop
✓ ASCII art decorative elements
✓ NO AI/ML mentions (data-driven only)

## Data Integration

The mockup is populated with enriched data from the pipeline:

**Source:** `outputs/cloud_pipeline_A70DFB79-3896-47AB-BF75-DD7C3EADAFEC_4_5005_c_20251016_151615.json`

**Enrichment Sources:**

- Spotify (artist profiles, top tracks)
- Google Places (venue details, ratings, contact info)
- Google CSE (artist bios, descriptions)
- Custom vision analysis (event atmosphere, visual style)

## How to View

Simply open the HTML files in any modern browser:

```bash
open frontend/event_page.html
```

Or double-click the file in Finder.

## Branding

**App Name:** De Onderbuik  
**Tagline:** Discover · Connect · Experience  
**Location:** Utrecht, Netherlands

## Next Steps

1. **Landing Page Mockup** - Create chronological event list page
2. **Dynamic Data Loading** - Add JavaScript to load from JSON files
3. **Event Filtering** - Add genre/date/venue filters
4. **Search Functionality** - Full-text search across events
5. **Backend Integration** - Connect to actual database

## Notes

- All CSS is modular and reusable
- No external dependencies (except fonts)
- Works offline (after fonts are cached)
- Fully responsive design
- Optimized for readability and information density
