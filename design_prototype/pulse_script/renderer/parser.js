/**
 * Pulse Script Parser - v2
 * 
 * Smarter parsing that handles multiline content and block scoping.
 */

const PulseParser = {
    parse(script) {
        const sections = this.splitDocuments(script);
        return {
            event: this.parseDocument(sections.event),
            entities: sections.entities.map(e => ({
                name: e.name,
                doc: this.parseDocument(e.content)
            }))
        };
    },

    splitDocuments(script) {
        const entityMarker = /^=== ENTITY: (.+?) ===/gm;
        const parts = script.split(entityMarker);
        
        const event = parts[0].trim();
        const entities = [];
        
        for (let i = 1; i < parts.length; i += 2) {
            const name = parts[i].trim();
            const content = (parts[i + 1] || '').trim();
            if (name && content) {
                entities.push({ name, content });
            }
        }
        
        return { event, entities };
    },

    parseDocument(content) {
        const lines = content.split('\n');
        const blocks = [];
        let i = 0;
        
        while (i < lines.length) {
            const line = lines[i].trim();
            if (!line) { i++; continue; }
            
            // Block Scoping
            if (line.startsWith('/block:')) {
                const blockResult = this.parseBlock(lines, i);
                blocks.push(blockResult.block);
                i = blockResult.nextIndex;
                continue;
            }
            
            // Primitive Parsing
            if (line.startsWith('/')) {
                const primitiveResult = this.parsePrimitive(lines, i);
                if (primitiveResult.block) {
                    blocks.push(primitiveResult.block);
                }
                i = primitiveResult.nextIndex;
                continue;
            }
            
            // Unprefixed text becomes a regular text block
            blocks.push({
                type: 'text',
                modifier: null,
                content: this.processInlineEntities(line).text,
                entities: this.processInlineEntities(line).entities
            });
            i++;
        }
        
        return blocks;
    },

    parsePrimitive(lines, startIndex) {
        const line = lines[startIndex].trim();
        let nextIndex = startIndex + 1;
        
        // /text:modifier or /text
        if (line.startsWith('/text')) {
            const match = line.match(/^\/text(?::(\w+))?\s*(.*)$/);
            const modifier = match[1] || null;
            let content = (match[2] || '').trim();
            
            // If content is empty on the line, look at subsequent lines until next /
            if (!content) {
                while (nextIndex < lines.length && !lines[nextIndex].trim().startsWith('/') && lines[nextIndex].trim() !== '') {
                    content += (content ? ' ' : '') + lines[nextIndex].trim();
                    nextIndex++;
                }
            }
            
            const processed = this.processInlineEntities(content);
            return {
                block: { type: 'text', modifier, content: processed.text, entities: processed.entities },
                nextIndex
            };
        }
        
        // /tag:category[values]
        if (line.startsWith('/tag:')) {
            const match = line.match(/^\/tag:(\w+)\s*\[?([^\]]*)\]?$/);
            if (match) {
                const category = match[1];
                const values = match[2].split(',').map(v => v.trim()).filter(Boolean);
                return { block: { type: 'tag', category, values }, nextIndex };
            }
        }
        
        // /value:category[value]
        if (line.startsWith('/value:')) {
            const match = line.match(/^\/value:(\w+)\s*\[?([^\]]*)\]?$/);
            if (match) {
                return { block: { type: 'value', category: match[1], value: match[2].trim() }, nextIndex };
            }
        }
        
        // /time
        if (line.startsWith('/time')) {
            const match = line.match(/^\/time(?::(\w+))?\s+(.+)$/);
            if (match) {
                return { block: { type: 'time', modifier: match[1] || null, value: match[2].trim() }, nextIndex };
            }
        }
        
        // /link
        if (line.startsWith('/link:')) {
            let match = line.match(/^\/link:(\w+)\[([^\]]+)\]\(([^)]+)\)$/);
            if (match) {
                return { block: { type: 'link', linkType: match[1], label: match[2].trim(), url: match[3].trim() }, nextIndex };
            }
            match = line.match(/^\/link:(\w+)\s*\[?([^\]]+)\]?$/);
            if (match) {
                const type = match[1];
                const url = match[2].trim();
                return { block: { type: 'link', linkType: type, label: this.getLinkLabel(type, url), url }, nextIndex };
            }
        }
        
        // /media
        if (line.startsWith('/media')) {
            const match = line.match(/^\/media\s+(.+)$/);
            if (match) {
                const url = match[1].trim();
                let mediaType = 'unknown';
                if (url.includes('spotify.com')) mediaType = 'spotify';
                else if (url.includes('youtube.com') || url.includes('youtu.be')) mediaType = 'youtube';
                else if (/\.(jpg|jpeg|png|gif|webp)$/i.test(url)) mediaType = 'image';
                return { block: { type: 'media', mediaType, url }, nextIndex };
            }
        }

        // Standalone Entity/Venue
        if (line.startsWith('/entity[')) {
            const match = line.match(/^\/entity\[([^\]]+)\]$/);
            if (match) return { block: { type: 'entity', name: match[1].trim(), standalone: true }, nextIndex };
        }
        if (line.startsWith('/venue')) {
            const match = line.match(/^\/venue\s*\[?([^\]]*)\]?$/);
            if (match) return { block: { type: 'venue', name: match[1].trim(), standalone: true }, nextIndex };
        }
        
        return { block: null, nextIndex: startIndex + 1 };
    },

    parseBlock(lines, startIndex) {
        const blockLine = lines[startIndex].trim();
        const typeMatch = blockLine.match(/^\/block:(\w+)/);
        const blockType = typeMatch ? typeMatch[1] : 'generic';
        
        const children = [];
        let i = startIndex + 1;
        
        while (i < lines.length) {
            const line = lines[i];
            if (line.startsWith('  ') && line.trim()) {
                const prim = this.parsePrimitive([line.trim()], 0);
                if (prim.block) children.push(prim.block);
                i++;
            } else if (line.trim() === '') {
                i++;
            } else {
                break;
            }
        }
        
        return { block: { type: 'block', blockType, children }, nextIndex: i };
    },

    getLinkLabel(type, url) {
        const labels = { tickets: 'Buy Tickets', website: 'Website', spotify: 'Spotify', instagram: 'Instagram' };
        return labels[type] || 'Link';
    },

    processInlineEntities(text) {
        const entities = [];
        let processed = text;
        const entityRegex = /\/(entity|venue)\[([^\]]+)\]/g;
        let match;
        let index = 0;
        while ((match = entityRegex.exec(text)) !== null) {
            const placeholder = `__${match[1].toUpperCase()}_${index}__`;
            entities.push({ type: match[1], name: match[2].trim(), placeholder });
            processed = processed.replace(match[0], placeholder);
            index++;
        }
        return { text: processed, entities };
    }
};

if (typeof module !== 'undefined' && module.exports) { module.exports = PulseParser; }
