# De Onderbuik v3 — Product Requirements Document

## Executive Summary

De Onderbuik is a conversational AI platform that transforms how people discover and organize cultural events. Using natural language understanding and a context-first architecture, it serves two primary users: **Event Seekers** who want to discover what's happening in their city, and **Event Organizers** who want to promote their events and manage ticketing—all through natural conversation.

## Product Vision

**"Every cultural event, accessible through conversation."**

We believe that discovering events shouldn't require navigating complex websites or apps. De Onderbuik makes event discovery as simple as asking a friend: "What's happening tonight in Utrecht?"

## Core Philosophy: Context-First

Unlike traditional event platforms with rigid forms and categories, De Onderbuik stores all information as rich, natural language contexts. This means:

- No dropdown menus to select "event type"
- No forms to fill out
- No structured databases to query
- Just natural conversation that understands intent

## User Personas

### 1. Event Seeker — "Lisa"

- **Age**: 28, digital nomad
- **Need**: Discover interesting events in new cities
- **Pain**: Doesn't know local venues, overwhelmed by options
- **Goal**: Find events that match her vibe without extensive research

### 2. Event Organizer — "Marcus"

- **Age**: 35, jazz venue owner
- **Need**: Promote events and sell tickets efficiently
- **Pain**: Managing multiple platforms, updating information
- **Goal**: Reach audience through simple poster upload and conversation

### 3. Artist/Performer — "Asha"

- **Age**: 31, electronic music producer
- **Need**: Promote upcoming shows, connect with fans
- **Pain**: Updating multiple platforms with tour dates
- **Goal**: Ensure fans know about performances

## Core Features

### Authentication & Onboarding

- Google OAuth login (required for all users)
- Profile automatically created from Google account
- Preferences learned through conversation, not forms

### Event Discovery (Seekers)

- Natural language queries: "What's happening tonight?"
- Semantic understanding: "cozy jazz bars" finds intimate venues
- Context-aware follow-ups: "Tell me more about the DJ"
- Direct ticket purchasing through conversation
- Media previews: Spotify tracks, YouTube videos inline

### Event Management (Organizers)

- Poster upload → automatic context extraction
- Conversational event setup: "Tickets are €25 early bird, €30 at door"
- Automatic enrichment of venue/artist information
- Ticketing integration through natural language
- Real-time updates: "We're sold out for Saturday"

### Intelligent Context System

- Every piece of information stored as narrative text
- Automatic enrichment via web research (Tavily)
- Semantic deduplication (same event, different posters)
- Progressive enhancement over time

## User Experience: Terminal UI

The entire experience happens in a rich terminal interface that feels like chatting with a knowledgeable friend:

```
╭─────────────────────────────────────────────────────────╮
│ De Onderbuik v3 — Your Cultural Concierge              │
│ Logged in as: lisa@gmail.com                           │
╰─────────────────────────────────────────────────────────╯
```

## Real-World Scenarios

### Scenario 1: Event Discovery in Utrecht

```terminal
🧑 Lisa: What's happening tonight in Utrecht?

🤖 De Onderbuik: I found 3 interesting events tonight in Utrecht:

📍 **Electronic Night at TivoliVredenburg**
   22:00 - 04:00 | Electronic/Techno

   Berlin-based DJ Palms Trax brings his eclectic mix of
   house, disco, and techno. Known for euphoric sets that
   blend vintage Chicago house with modern production.

   💶 Tickets: €18 (few remaining)
   🎵 Listen: "Equation" on Spotify [▶️ Play preview]

📍 **Jazz Café at Jazzcafé Alto**
   21:00 - 01:00 | Live Jazz

   Local saxophone quartet performs bebop classics.
   Intimate venue (capacity 80) with exceptional acoustics.
   Historic jazz bar operating since 1952.

   💶 Free entry, donations welcome

📍 **Comedy Night at The Basket**
   20:30 - 22:30 | Stand-up (English)

   International comedians trying new material. Previous
   performers include Edinburgh Fringe winners. Bar food
   available.

   💶 Tickets: €12

🧑 Lisa: Tell me more about Palms Trax. What's his style like?

🤖 De Onderbuik: Palms Trax (Jay Donaldson) is fascinating! He's a
British producer who moved to Berlin and became integral to the
Dekmantel scene. His style is hard to pin down—he seamlessly
blends:

• **Vintage Chicago house** with modern production techniques
• **UK rave nostalgia** from the early 90s
• **Ambient textures** that create emotional depth

He has 142K monthly Spotify listeners and his track "Equation"
(2.8M plays) perfectly captures his sound—euphoric but never
cheesy, nostalgic but fresh.

🎵 Here's his essential tracks:
- "Equation" [▶️ Play] — Ethereal house journey
- "Sumo Acid Crew" [▶️ Play] — Raw acid techno
- "John Everyday" [▶️ Play] — Melancholic disco

His DJ sets are known for taking dancers on a journey—starting
deep and dubby, building to euphoric peaks around 2am.

Previous TivoliVredenburg shows sold out. Tonight's event has
about 30 tickets left.

🧑 Lisa: Perfect! Can I get 2 tickets?

🤖 De Onderbuik: Excellent choice! Let me set up 2 tickets for
Palms Trax at TivoliVredenburg tonight.

📋 **Order Summary**
Event: Palms Trax at TivoliVredenburg
Date: Tonight (March 15), 22:00
Tickets: 2 × €18 = €36
Payment: Google Pay linked to lisa@gmail.com

Shall I complete this purchase? [Yes/No]

🧑 Lisa: Yes

🤖 De Onderbuik: ✅ **Tickets confirmed!**

Your tickets have been sent to lisa@gmail.com and added to your
Google Wallet. QR codes are ready for scanning at the door.

📍 **Getting there**: TivoliVredenburg is 5 min walk from
Utrecht Centraal. Enter via Vredenburgkade 11.

🍺 **Tip**: The venue bar gets busy after midnight. There's a
quieter bar on the 2nd floor balcony with the same prices.

See you on the dancefloor! 🎵

🧑 Lisa: Any good places for dinner nearby before the show?

🤖 De Onderbuik: Great thinking! Here are my top picks within
5 minutes of TivoliVredenburg:

🍜 **Meneer Smakers** (2 min walk)
   Modern European | €€ | Closes 22:00
   Local favorite for pre-concert dining. Their sharing plates
   menu (€35 pp) is perfect for 20:00 reservation. Known for
   natural wines and vegetarian options.

🍕 **Il Pozzo** (3 min walk)
   Italian | €€ | Closes 23:00
   Authentic Neapolitan pizza in a cozy cellar. Quick service
   means you can eat at 21:00 and still make the show. The
   burrata is exceptional.

🌮 **Taqu** (1 min walk)
   Mexican Street Food | € | Closes 22:00
   Quick tacos and cocktails. Perfect if you want something
   fast and casual. Their fish tacos are legendary among
   TivoliVredenburg regulars.

Since doors open at 22:00 and Palms Trax likely starts around
23:00, you have flexibility. Want me to check availability at
any of these?
```

### Scenario 2: Event Organizer Posting an Event

```terminal
🧑 Marcus: I want to add our jazz night poster for next Saturday

🤖 De Onderbuik: Perfect! I'll help you set up your jazz night.
Please upload the poster image and I'll extract the details.

🧑 Marcus: [Uploads poster image]

🤖 De Onderbuik: Beautiful poster! I can see this is for
**"Late Night Jazz Sessions"** at Jazzcafé de Spieghel on
March 22. Let me extract what I found:

📍 **Event Details Extracted:**
- Title: Late Night Jazz Sessions
- Venue: Jazzcafé de Spieghel, Amsterdam
- Date: Saturday, March 22, 2024
- Time: 21:30 - 02:00
- Features: The Artvark Saxophone Quartet

I'm now enriching this information. Meanwhile, tell me about
ticketing for this event.

🧑 Marcus: Tickets are €22 in advance, €27 at the door. We have
a capacity of 120. Early bird special is €18 until March 18.

🤖 De Onderbuik: Excellent! I've set up your ticketing:

💶 **Ticket Tiers:**
- Early Bird: €18 (until March 18)
- Advance: €22 (March 19-21)
- Door: €27 (if available)
- Capacity: 120

Now enriching your event with additional context...

✨ **Enrichment Complete!**

I've discovered that Artvark Saxophone Quartet:
- Won the BMW Welt Jazz Award in 2019
- Known for explosive free jazz and funk fusion
- 4 saxophones, no rhythm section needed
- Their album "Homelands" praised by DownBeat Magazine

Your venue Jazzcafé de Spieghel:
- Operating since 1996 in a 17th-century building
- Known for intimate atmosphere (that 120 capacity!)
- Previous notable performances: Cory Henry, Snarky Puppy members

Would you like to add any special notes? Table reservations?
Dinner packages?

🧑 Marcus: Yes, we offer a dinner + show package for €55 which
includes a 3-course meal at 19:00

🤖 De Onderbuik: Perfect! I've added the dinner package:

🍽️ **Dinner + Show Package**
- 3-course meal at 19:00
- Reserved table for the show
- €55 total (save €12)
- Limited to 40 packages

Your event is now live and discoverable! People searching for:
- "Jazz in Amsterdam"
- "Saturday night music"
- "Saxophone performances"
- "Dinner and show experiences"

...will all find your event through our semantic search.

📊 **Your Dashboard Access:**
- Track ticket sales in real-time
- Update availability
- Message attendees
- Total cost: €2.50 + 3% of ticket sales

Shall I show you how to track sales?

🧑 Marcus: What's the total cost for using your platform?

🤖 De Onderbuik: Here's our transparent pricing for your event:

💰 **Platform Costs:**

**Setup Fee:** €2.50 (one-time)
- Poster processing & context extraction
- Venue/artist enrichment
- Listing activation

**Transaction Fee:** 3% of ticket sales
- Example: If you sell all 120 tickets at average €23 = €82.80
  in fees

**What's Included:**
✅ Ticketing system with QR codes
✅ Google Pay/Apple Pay integration
✅ Real-time sales dashboard
✅ Attendee messaging system
✅ Automatic social media snippets
✅ Context enrichment (artist bios, venue history)
✅ Semantic discovery (found through natural language)
✅ Refund management

**No charges for:**
- Event updates/changes
- Cancelled events (full refund of setup fee)
- Messaging attendees
- Sales reports

For your event selling 120 tickets, total platform cost would
be approximately €85.30 (3.1% of gross). Compare that to
traditional platforms charging 5-7% + payment processing!

Want to see a projection of your revenue after fees?
```

### Scenario 3: Discovering Artist Information

```terminal
🧑 Lisa: I keep seeing posters for "Joris Voorn" around Amsterdam.
Who is he?

🤖 De Onderbuik: Joris Voorn is a Dutch electronic music legend!
Let me paint you a picture:

🎧 **The Artist**
Born in Tilburg, now Amsterdam-based, Joris Voorn has been
shaping electronic music since 1997. He started as an architect
(yes, designing buildings!) before music took over. That
architectural precision shows in his productions—every element
perfectly placed.

🎵 **The Sound**
His style bridges Detroit techno, deep house, and progressive
sounds. Think:
- Melodic but never cheesy
- Deep but always danceable
- Technical but emotional

**Essential Tracks:**
🎵 "Ringo" [▶️ Play] — His breakthrough, dark and hypnotic
🎵 "The Matrix" [▶️ Play] — Peak-time techno perfection
🎵 "Looks Good" [▶️ Play] — Collaboration with Dante Thomas

📊 **The Numbers**
- 310K monthly Spotify listeners
- Residencies: Fabric (London), DC10 (Ibiza)
- Labels: Green, Rejected, his own Spectrum

🎪 **Upcoming Shows in Amsterdam:**
- **March 28**: Warehouse Elementenstraat (6-hour set!)
- **April 15**: Loveland Festival (closing main stage)
- **May 3**: Pleinvrees Festival

His extended sets are legendary—he builds a narrative over
hours, not just dropping bangers. Warehouse Elementenstraat
is special: raw space, Funktion-One sound, 500 capacity.

Want to hear what makes him special? I can play you his
essential mix from BBC Radio 1.

🧑 Lisa: Yes! And tell me about that warehouse party

🤖 De Onderbuik: 🎵 [▶️ Now Playing: Joris Voorn - BBC Essential Mix]

While that plays, let me tell you about this warehouse party—
it's going to be special:

📍 **Joris Voorn All Night Long**
Warehouse Elementenstraat | March 28 | 23:00 - 06:00

**The Venue:**
This isn't a regular club—it's a raw industrial space in
Amsterdam Noord. Former shipping warehouse, now underground
venue. Concrete floors, steel beams, minimal decoration.
The focus is purely on sound and space.

**The Setup:**
- Funktion-One soundsystem (same as Berghain!)
- No VIP, no tables, just one dancefloor
- Minimal lighting—mostly strobes and spots
- 500 capacity (intimate for Joris)

**The Experience:**
When Joris plays "all night long," he means it. Expect:
- 23:00-01:00: Deep, dubby warmup
- 01:00-03:00: Building energy, classic Joris
- 03:00-05:00: Peak techno madness
- 05:00-06:00: Emotional sunrise closure

💶 **Tickets:** €38 + booking fee
⚠️ **Status:** 70% sold (〜150 tickets left)

**Insider Tips:**
🚲 Bike there—no good public transport after 01:00
🧥 No cloakroom—dress light or use lockers (€4)
💊 Zero tolerance policy—they check properly
🚬 Smoking area is legendary for sunrise views

The last time Joris played here (October 2023), people still
talk about his closing with an unreleased remix of "Sandstorm"
at 05:45am. Yes, THAT Sandstorm. It worked.

Want me to grab you a ticket? At this rate, it'll sell out by
Monday.
```

### Scenario 4: Multi-Event Planning

```terminal
🧑 Lisa: I have friends visiting Amsterdam next weekend. Can you
plan our Friday and Saturday?

🤖 De Onderbuik: Exciting! Let me craft a perfect Amsterdam
weekend for you and your friends. First, help me understand
the vibe:

What are you into? (You can mix!)
- Music scenes: electronic/jazz/indie/classical?
- Also interested in: art/comedy/food/cultural?
- Energy level: party hard or cultural exploration?

🧑 Lisa: We love electronic music and good food. Want to party
Friday, something cultural Saturday afternoon, then party again
Saturday night

🤖 De Onderbuik: Perfect combo! Here's your curated weekend:

🌟 **FRIDAY MARCH 21**

🍽️ **19:30 - REM Eiland**
Former pirate TV platform, now restaurant. 3-course menu €42.
Panoramic river views, 15min ferry from Centraal. Book the
sunset slot—unforgettable.

🎵 **23:00 - Shelter Amsterdam**
Underground club in former WW2 bunker under A'DAM Tower.

**Playing:** Dasha Rush (live) + Stranger
Dasha's industrial techno live sets are intense—like being
inside a beautiful machine. Perfect Friday energy.

💶 Tickets: €16 (→ Get tickets)
🚢 Free ferry from Centraal runs all night

🌟 **SATURDAY MARCH 22**

☕ **11:00 - Breakfast at Café de Reiger**
Cure hangover with their legendary farmers breakfast (€14).
Local spot, no tourists.

🎨 **14:00 - Foam Photography Museum**
"AI-Generated Realities" exhibition. Questions what's real
in digital age. Not heavy, visually stunning.

💶 Entry: €12.50 (→ Book slot)
⏱️ Perfect in 90 minutes

🍜 **18:00 - Foodhallen**
Indoor food market, 20+ stands. Everyone finds something.
Try: Viet View (pho), Le Big Fish (seafood), Gin Bar.

🎵 **23:30 - De School**
24-hour license venue in former technical school.

**Playing:** Courtesy (3-hour set)
Copenhagen's Courtesy brings precision—every track perfectly
placed. The garden will be open if weather permits. Her sets
journey from disco through electro to techno.

💶 Tickets: €17.50 (→ Get tickets)
🌙 Open until 08:00 Sunday

📊 **Total Damage:**
- Food: ~€100 pp
- Culture: €12.50 pp
- Parties: €33.50 pp
- **Weekend total: ~€146 per person**

**Pro Tips:**
🚲 Get day bikes from Swapfiets (€20/weekend)
💊 Both clubs have zero tolerance—don't risk it
🎫 I can book everything now—venues sell out
📱 Download GVB app for late night transport

Want me to book all tickets now? Or adjust anything?

🧑 Lisa: Book everything! For 4 people

🤖 De Onderbuik: Brilliant! Booking your Amsterdam weekend for 4:

⏳ **Securing everything...**

✅ **CONFIRMED:**

**Friday March 21:**
- REM Eiland: Table for 4 at 19:30 (sunset view!)
- Shelter: 4 tickets for Dasha Rush
  Entry QR codes → lisa@gmail.com

**Saturday March 22:**
- Foam Museum: 4 tickets, 14:00 slot
- De School: 4 tickets for Courtesy
  (Note: De School uses name matching—bring IDs!)

📧 **Confirmations sent to lisa@gmail.com**

📱 **Added to your calendar with:**
- Addresses & Google Maps links
- Transport instructions
- Entry requirements

💰 **Payment processed:**
- Tickets: €184 (€46 × 4)
- Service fee: €5.52
- **Total: €189.52**

🎉 **Your weekend is set!**

Quick reminders:
- REM Eiland: Book ferry return (last boat 01:00)
- Shelter: Through A'DAM Tower lobby after midnight
- Foam: Lockers available, bags not allowed in exhibition
- De School: Cash for cloakroom (€3), cards at bar

Want me to find backup plans in case anyone's not feeling the
late night Saturday?
```

## Technical Architecture

### Context Storage System

All information stored as natural language narratives:

```text
[Context Document Example]
"Shelter Amsterdam is an underground electronic music club
located in the basement of A'DAM Tower. Originally built as
a WW2 air raid shelter, it maintains the raw concrete
aesthetic. 700 capacity, Funktion-One soundsystem. Known
for 24-hour licenses and Sunday morning sessions. Regular
residents include Job Jobse and Elias Mazian. Tickets
typically €12-20. Under 21 not admitted."
```

### Semantic Search

Instead of SQL queries:

```sql
SELECT * FROM venues WHERE type='club' AND city='Amsterdam'
```

We use semantic understanding:

```text
"underground techno clubs" → finds Shelter, De School, Warehouse
"intimate jazz venues" → finds Alto, Bourbon Street, Spieghel
"sunday morning parties" → finds relevant events
```

### Progressive Enhancement

Contexts grow richer over time:

```text
Initial: "DJ at Paradiso on March 15"
     ↓
After enrichment: "DJ Palms Trax performs at Paradiso Amsterdam
on March 15. British artist based in Berlin, known for blending
Chicago house with UK rave nostalgia. 142K Spotify listeners..."
     ↓
After event: "...Previous show sold out, crowd peaked at 2:30am
with unreleased tracks. Excellent sound in main room..."
```

## User Journey Maps

### New User Onboarding

```
1. Google Login → Profile created
2. "Welcome! What kind of events do you love?"
3. Natural conversation learns preferences
4. First recommendation based on chat
5. Successful event → preference refined
```

### Event Discovery Flow

```
Query → Semantic Search → Context Assembly → Natural Response
   ↓                           ↓                    ↓
"Jazz tonight"          Finds jazz contexts    Formatted results
                        Ranks by relevance     With rich details
```

### Organizer Publishing Flow

```
Poster Upload → Context Extraction → Enrichment → Live Listing
      ↓               ↓                  ↓            ↓
   Image AI      Natural language    Web research   Searchable
```

## Success Metrics

### User Engagement

- Daily active seekers
- Events discovered per session
- Tickets purchased through platform
- Context enrichment quality score

### Organizer Success

- Time from poster to live listing (<2 min)
- Ticket sales conversion rate
- Repeat organizer rate
- Revenue per event

### System Performance

- Query to response time (<1s)
- Context retrieval relevance (>0.75)
- Enrichment completeness (>80%)
- Zero schema change downtime

## Security & Privacy

- Google OAuth for authentication
- No password management needed
- Event data is public
- User preferences stored as context
- Payment via Google Pay (PCI compliant)
- GDPR compliant with right to deletion

## Revenue Model

### For Seekers

- **Free**: Event discovery and information
- **Premium** (€4.99/mo): Early access to tickets, personalized recommendations, group planning tools

### For Organizers

- **Setup**: €2.50 per event
- **Transaction**: 3% of ticket sales
- **Premium** (€49/mo): Analytics, audience insights, priority support

## Platform Requirements

### Technical Stack

- **Backend**: FastAPI + LangGraph
- **AI**: OpenRouter (configurable models) + Tavily enrichment
- **Storage**: Pinecone (vectors) + Firestore (content)
- **Cache**: Redis for hot contexts
- **Auth**: Firebase Authentication
- **Payments**: Stripe Connect

### Interface

- **Primary**: Terminal UI (rich text)
- **Web**: HTMX for minimal interactivity
- **Mobile**: Progressive Web App
- **API**: REST for third-party integration

## Future Expansions

### Phase 1 (Core)

- Event discovery via chat
- Poster upload → context
- Basic ticketing
- User memory

### Phase 2 (Enhancement)

- Multi-city support
- Artist pages with auto-updates
- Social features (share events)
- Recommendation engine

### Phase 3 (Platform)

- API for venues
- White-label for festivals
- Corporate event packages
- Advanced analytics

## Conclusion

De Onderbuik v3 represents a paradigm shift in event platforms. By treating all information as context rather than structured data, we create infinite flexibility while maintaining semantic understanding. Users experience this as natural conversation with a knowledgeable friend who happens to know everything happening in the city.

The context-first architecture means:

- No forms to fill
- No categories to choose
- No schemas to maintain
- Just natural conversation

This is the future of event discovery: **Human-like understanding at digital scale.**
