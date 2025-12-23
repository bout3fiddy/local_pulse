# Pulse Script: The Vision

## 1. The Problem: The "Dead" Event Page

The current state of digital event discovery is broken. Event pages are typically static, unstructured "dead ends."

- **Unstructured Data:** Information is trapped in blobs of text. Dates, times, lineups, and ticket prices are often buried in paragraphs or inconsistent formats.
- **Low Information Density:** Descriptions are often marketing fluff ("Join us for a unique experience!") rather than rich, actionable context.
- **Disconnected Entities:** A mention of an artist is just text. If you want to know more about them, you have to leave the page, search Google, find their Spotify, find their Instagram, etc. By the time you come back, you've lost momentum.
- **One-Size-Fits-All:** The same event page is served to everyone, regardless of whether they are a die-hard fan or a casual browser.

We are building a system to turn these "dead" pages into **living, structured, and deeply interconnected documents.**

## 2. The Solution: Pulse Script

Pulse Script is a domain-specific language (DSL) and a design system that treats an event page not as a static HTML template, but as a **dynamic composition of intelligent blocks.**

It is inspired by the "block-based" architecture of tools like Notion, but specialized for the domain of cultural events.

### Core Philosophy

1.  **Everything is a Primitive:** The atomic unit of an event page is a "primitive" (`/text`, `/time`, `/entity`, `/venue`, `/media`). These primitives are the building blocks that can be composed into larger structures.
2.  **Deep Interconnectivity:** Every entity (artist, venue, organizer) is a first-class citizen. A mention of "Omar Souleyman" isn't just text; it's an interactive `/entity` block that holds the state of that artist's entire digital presence (bio, top tracks, social links, upcoming gigs).
3.  **Separation of Content & Presentation:** The _Context Document_ contains the raw knowledge. The _Pulse Script_ defines the structure. The _Renderer_ determines the visual output. This allows the same event data to be rendered as a poster, a mobile card, an email digest, or a voice briefing.
4.  **Editorial Authority:** The system mimics the voice of a knowledgeable local editor. It cuts through marketing fluff to extract specific, concrete details—genres, origins, discographies, and key context.

## 3. The Architecture

The pipeline consists of four distinct stages:

### Stage 1: The Context Document (The "Brain Dump")

This is the raw material. Our enrichment pipeline scrapes the web, aggregates data from ticket providers, venues, and social media, and compiles it into a massive, unstructured text file. It contains _everything_ we know about the event, but it's messy and unrefined.

### Stage 2: The Compiler Agent (The "Editor")

We use a Large Language Model (LLM) as an intelligent compiler. This agent reads the Context Document and "compiles" it into Pulse Script.

- **It Filters:** Removing generic fluff and marketing speak.
- **It Structures:** Converting loose text into strict primitives (e.g., extracting "Doors open at 7" into `/time 19:00`).
- **It Connects:** Identifying entities and wrapping them in `/entity[]` tags to create deep links.

### Stage 3: Pulse Script (The Intermediate Representation)

The output of the compiler is a Pulse Script file. It looks like a clean, markdown-like code:

```pulse
/text:title
Omar Souleyman at TivoliVredenburg

/tag:genre[Dabke, Techno]

/text
The King of techno-dabke returns. /entity[Omar Souleyman] brings his high-energy Syrian wedding music to /venue[TivoliVredenburg].
```

This script is human-readable and machine-parseable. It is the "source code" of the event experience.

### Stage 4: The Renderer (The "Lens")

The renderer takes the Pulse Script and paints it onto the screen. Our current prototype uses a **"Swiss Grid" / "Monochrome Typographic"** aesthetic:

- **Brutalist & Functional:** High contrast, bold typography, strict grid alignment.
- **Information-First:** No decorative distractions.
- **Interactive Overlays:** Clicking an entity doesn't navigate away; it opens a context-rich "Entity Card" overlay, keeping the user immersed in the event flow.

## 4. The "Entity Card" Concept

A key innovation is the Entity Card. When a user clicks an artist's name, they aren't sent to a generic profile page. They are presented with a focused, compiled "micro-document" about that artist.

- **Bio & Context:** Who are they? Where are they from?
- **Key Tracks:** Integrated Spotify/SoundCloud embed.
- **Social Proof:** Direct links to Instagram, RA, etc.
- **Role:** Are they the headliner? Support? Visual artist?

This recursive structure (an Event Document containing Entity Documents) means a user can explore an entire lineup without ever leaving the context of the main event card.

## 5. Future Direction

- **Dynamic Personalization:** Because the page is generated on the fly, we can tailor the Pulse Script to the user. A techno fan might see a description emphasizing the electronic aspects, while a world music fan sees the cultural context.
- **Multi-Platform Rendering:** The same Pulse Script could be rendered into a native iOS widget, a plain-text email summary, or a calendar attachment.
- **Live Updates:** If the set times change, we simply update the `/block:lineup` in the script, and the renderer reflects it instantly.

---

**In summary:** Pulse Script is an attempt to bring the structure, intelligence, and composability of modern software engineering to the messy, human world of event discovery.
