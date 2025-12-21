/**
 * Sample Pulse Script Data
 * 
 * Output from the Pulse Compiler Agent using Gemini 2.5 Flash Lite.
 * Context: Omar Souleyman concert at TivoliVredenburg.
 */

const SAMPLE_PULSE_SCRIPT = `/text:title
Omar Souleyman & Special Guests at TivoliVredenburg

/text:subtitle
Presented by TivoliVredenburg

/tag:genre[Dabke, Techno, Electronic]

/tag:vibe[Vibrant, Energetic, Cultural Fusion, Festive]

/text
Syrian artist /entity[Omar Souleyman], known as the 'King of techno-dabke,' brings his distinctive sound to /venue[TivoliVredenburg]. Originally a wedding singer in Syria, Souleyman gained international acclaim for his progressive fusion of techno and traditional Dabke, particularly after releasing his Four Tet-produced debut 'Wenu Wenu' in 2013. His music reflects influences from Arab, Kurdish, Assyrian, and Turkish communities near the Syrian-Turkish border.

/media https://open.spotify.com/artist/11dMqVZY4PHgVL80tejvHK

/text
Souleyman's global status is marked by performances at major festivals like Glastonbury and the Nobel Peace Prize Concert. He was recognized with the GQ Middle East 'Men of the Year'-award in 2022. His recent album 'Erbil' pays tribute to the Iraqi city that offered him refuge.

/text
The evening features special guests /entity[DJ MaHerrie] and /entity[DJ Imadiddin]. DJ MaHerrie, based in the Netherlands, specializes in a high-energy fusion of Middle Eastern rhythms and European electronic genres, and also teaches dabke dance workshops. DJ Imadiddin, a Dutch DJ and producer originally from Syria, often incorporates hiphop, salsa, and African vibes alongside electronic music in his sets.

/block:lineup
  /time 19:30 - DJ MaHerrie
  /time 20:15 - DJ Imadiddin
  /time 21:00 - Omar Souleyman

/text:warning
U-pas holders can purchase tickets at the box office for €5, subject to availability.

/block:details
  /time 2025-12-20T19:00:00+01:00
  /value:price[€5 - €33.75]
  /venue TivoliVredenburg

/block:links
  /link:tickets[https://www.tivolivredenburg.nl/agenda/16843915/omar-souleyman-special-guests-20-12-2025]
  /link:website[https://www.tivolivredenburg.nl/]

=== ENTITY: Omar Souleyman ===

/text:title
Omar Souleyman

/tag:role[Headliner]
/tag:genre[Dabke, Electronic]
/tag:origin[Syria]

/text:bio
Omar Souleyman is a Syrian singer, born in 1966, internationally known as the 'King of techno-dabke.' His career began in 1994 singing at weddings, leading to the unofficial release of over 500 albums. His distinctive sound blends Middle Eastern melodies with throaty vocals, ululating keyboards, and electronic beats. He gained international recognition after relocating due to the civil war, performing at major festivals like Glastonbury and receiving the GQ Middle East 'Men of the Year'-award in 2022.

/media https://open.spotify.com/artist/11dMqVZY4PHgVL80tejvHK

/block:highlights
  /text Performed at Glastonbury and the Nobel Peace Prize Concert.
  /text Received the GQ Middle East 'Men of the Year'-award in 2022.
  /text Released 'Wenu Wenu' (2013) produced by Four Tet.
  /text Released 'Erbil' (2015), a tribute to the Iraqi city.

/block:links
  /link:website[http://omarsouleyman.virb.com]
  /link:instagram[https://www.instagram.com/osouleyman/]
  /link:facebook[https://www.facebook.com/p/Omar-Souleyman-100050305307268/]
  /link:spotify[https://open.spotify.com/artist/11dMqVZY4PHgVL80tejvHK]

=== ENTITY: TivoliVredenburg ===

/text:title
TivoliVredenburg

/tag:role[Venue]

/text:bio
TivoliVredenburg in Utrecht is a contemporary music complex known for hosting a diverse array of events, from classical performances to specialized club shows. It features multiple acoustically designed halls, including the Ronda where this concert will take place. The venue serves as a central hub for various music genres and cultural experiences.

/value:year[Est. 2014]

/block:links
  /link:website[https://www.tivolivredenburg.nl/]
  /link:instagram[https://www.instagram.com/tivolivredenburg/]

=== ENTITY: DJ MaHerrie ===

/text:title
DJ MaHerrie

/tag:role[Special Guest]
/tag:genre[Speed Dabke, Techno, Arab Acid]
/tag:origin[Netherlands]

/text:bio
DJ MaHerrie is a Netherlands-based DJ specializing in a high-energy fusion of Middle Eastern rhythms, such as Speed Dabke, and European electronic genres like techno and Arab acid. He is also known for teaching dabke dance workshops.

/block:links
  /link:website[https://maherrie.com/Home/]
  /link:instagram[https://www.instagram.com/djmaherrie/?hl=en]

=== ENTITY: DJ Imadiddin ===

/text:title
DJ Imadiddin

/tag:role[Special Guest]
/tag:genre[Hiphop, Salsa, Electronic]
/tag:origin[Syria]

/text:bio
DJ Imadiddin is a Dutch DJ and producer originally from Syria. He performs at venues like TivoliVredenburg, with sets that often feature genres such as hiphop, salsa, and African vibes, alongside electronic music.

/block:links
  /link:instagram[https://www.instagram.com/imadiddin_/]
  /link:facebook[https://www.facebook.com/imadiddinS/]
  /link:spotify[https://open.spotify.com/artist/4NKfJW6BbahVdfXCLupiun]`;

// Export for use
if (typeof module !== 'undefined' && module.exports) {
    module.exports = SAMPLE_PULSE_SCRIPT;
}

