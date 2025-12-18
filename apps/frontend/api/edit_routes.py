"""
Edit endpoints for event editing feature.

Allows poster uploaders to edit their events: update fields, replace images,
manage performers, and set status flags.
"""
import logging
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Body, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apps.frontend.database import db
from apps.frontend.api.auth import verify_auth_token
from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor
from apps.frontend.config import get_settings
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()


class PerformerData(BaseModel):
    """Performer data model for rich editing."""
    name: str
    entity_type: Optional[str] = "Performer"
    description: Optional[str] = None
    instagram_url: Optional[str] = None
    facebook_url: Optional[str] = None
    website_url: Optional[str] = None
    spotify_url: Optional[str] = None


class UpdatePosterRequest(BaseModel):
    """Request model for updating poster data."""
    title: Optional[str] = None
    description: Optional[str] = None
    event_datetime: Optional[str] = None
    door_time: Optional[str] = None
    pricing: Optional[Dict[str, Any]] = None
    is_cancelled: Optional[bool] = None
    is_sold_out: Optional[bool] = None
    is_postponed: Optional[bool] = None
    venue_name: Optional[str] = None
    venue_address: Optional[str] = None
    venue_place_id: Optional[str] = None
    location: Optional[str] = None
    ticketing_url: Optional[str] = None
    event_page_url: Optional[str] = None
    performers_add: Optional[List[Dict[str, Any]]] = None  # Can be PerformerData objects or simple name strings
    performers_remove: Optional[List[str]] = None


@router.get("/api/poster/{poster_id}/can-edit")
async def can_edit_poster(
    poster_id: str,
    user_email: str = Depends(verify_auth_token)
):
    """
    Check if user can edit this poster.
    
    @type poster_id: str
    @param poster_id: UUID of the poster
    
    @type user_email: str
    @param user_email: User email from auth token
    
    @rtype: JSONResponse
    @return: {can_edit: bool, reason: str}
    """
    try:
        can_edit = await db.verify_poster_ownership(poster_id, user_email)
        
        if can_edit:
            return JSONResponse(content={"can_edit": True, "reason": "User owns this poster"})
        else:
            return JSONResponse(content={"can_edit": False, "reason": "User does not own this poster"})
    except Exception as e:
        logger.error(f"Error checking edit permission: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to check edit permission: {str(e)}")


async def lookup_and_update_venue(
    poster_id: str,
    venue_name: str,
    venue_address: str,
    conn,
    place_id: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Lookup venue using Google Places API and update entities table.
    
    @type poster_id: str
    @param poster_id: UUID of the poster
    
    @type venue_name: str
    @param venue_name: Name of the venue
    
    @type venue_address: str
    @param venue_address: Address of the venue
    
    @type conn: asyncpg.Connection
    @param conn: Database connection
    
    @type place_id: Optional[str]
    @param place_id: Google Places place_id if available from autocomplete
    
    @rtype: Optional[Dict[str, Any]]
    @return: Google Places data if found, None otherwise
    """
    try:
        # Initialize Google Places extractor
        api_key = os.getenv("GOOGLE_PLACES_API_KEY")
        
        if not api_key:
            logger.warning("Google Places API key not configured, skipping venue lookup")
            return None
        
        extractor = GooglePlacesExtractor(api_key=api_key)
        
        # Build search query - if place_id is provided, use venue_name/address for search
        # (The place_id will be stored from autocomplete selection)
        query = f"{venue_name}, {venue_address}" if venue_address else venue_name
        
        if not query.strip():
            logger.warning("No venue query provided")
            return None
        
        # Search for venue
        places = extractor.search_places(
            query=query,
            max_results=1,
            region_code="NL"  # Netherlands
        )
        
        if not places:
            logger.warning(f"No Google Places results for: {query}")
            return None
        
        place = places[0]
        
        # If place_id was provided from autocomplete, prefer it over search result
        if place_id:
            place['id'] = place_id
        
        # Parse Google Places response into our format
        # Use place_id from parameter if provided (from autocomplete), otherwise use search result id
        final_place_id = place_id or place.get("id")
        
        google_places_data = {
            "name": place.get("displayName", {}).get("text", venue_name) if isinstance(place.get("displayName"), dict) else (place.get("name") or venue_name),
            "address": place.get("formattedAddress", venue_address) if place.get("formattedAddress") else (place.get("address") or venue_address),
            "rating": place.get("rating"),
            "website": place.get("websiteUri") or place.get("website"),
            "phone": place.get("internationalPhoneNumber") or place.get("nationalPhoneNumber") or place.get("phone"),
            "google_maps_uri": place.get("googleMapsUri") or place.get("google_maps_uri"),
            "place_id": final_place_id,
            "addressComponents": place.get("addressComponents", []) or place.get("address_components", [])
        }
        
        # Update or create venue entity
        # First, delete any existing venue entities for this poster
        await conn.execute("""
            DELETE FROM entities 
            WHERE poster_id = $1 
            AND entity_type IN ('Venue', 'venue', 'VENUE')
        """, poster_id)
        
        # Then insert the new venue entity
        await conn.execute("""
            INSERT INTO entities (
                poster_id, name, entity_type, confidence,
                google_places, enriched_at, enrichment_version
            ) VALUES ($1, $2, $3, $4, $5, NOW(), 'v3_manual_edit')
        """, poster_id, venue_name, 'Venue', 0.95, json.dumps(google_places_data))
        
        logger.info(f"✅ Updated venue entity for poster {poster_id}: {venue_name}")
        return google_places_data
        
    except Exception as e:
        logger.error(f"Error looking up venue: {e}", exc_info=True)
        return None


@router.patch("/api/poster/{poster_id}")
async def update_poster(
    poster_id: str,
    request: UpdatePosterRequest,
    user_email: str = Depends(verify_auth_token)
):
    """
    Update event data. Only the poster uploader can edit.
    
    @type poster_id: str
    @param poster_id: UUID of the poster
    
    @type user_email: str
    @param user_email: User email from auth token
    
    @rtype: JSONResponse
    @return: Success status
    """
    try:
        # Verify ownership
        can_edit = await db.verify_poster_ownership(poster_id, user_email)
        if not can_edit:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to edit this poster"
            )
        
        async with db.pool.acquire() as conn:
            async with conn.transaction():
                # Update events table - build SET clause dynamically
                event_updates = []
                event_params = []
                param_idx = 1
                
                if request.title is not None:
                    event_updates.append(f"title = ${param_idx}")
                    event_params.append(request.title)
                    param_idx += 1
                
                if request.description is not None:
                    event_updates.append(f"description = ${param_idx}")
                    event_params.append(request.description)
                    param_idx += 1
                
                if request.event_datetime is not None:
                    # Parse ISO datetime string
                    dt = datetime.fromisoformat(request.event_datetime.replace('Z', '+00:00'))
                    event_updates.append(f"event_datetime = ${param_idx}")
                    event_params.append(dt)
                    param_idx += 1
                
                if request.door_time is not None:
                    # Parse HH:MM time string
                    from datetime import time as dt_time
                    time_parts = request.door_time.split(':')
                    door_dt_time = dt_time(int(time_parts[0]), int(time_parts[1]) if len(time_parts) > 1 else 0)
                    event_updates.append(f"door_time = ${param_idx}")
                    event_params.append(door_dt_time)
                    param_idx += 1
                
                if request.pricing is not None:
                    event_updates.append(f"pricing = ${param_idx}::jsonb")
                    event_params.append(json.dumps(request.pricing))
                    param_idx += 1
                
                if request.is_cancelled is not None:
                    event_updates.append(f"is_cancelled = ${param_idx}")
                    event_params.append(request.is_cancelled)
                    param_idx += 1
                
                if request.is_sold_out is not None:
                    event_updates.append(f"is_sold_out = ${param_idx}")
                    event_params.append(request.is_sold_out)
                    param_idx += 1
                
                if request.is_postponed is not None:
                    event_updates.append(f"is_postponed = ${param_idx}")
                    event_params.append(request.is_postponed)
                    param_idx += 1
                
                if request.location is not None:
                    event_updates.append(f"location = ${param_idx}")
                    event_params.append(request.location)
                    param_idx += 1
                
                if request.event_page_url is not None:
                    event_updates.append(f"event_page_url = ${param_idx}")
                    event_params.append(request.event_page_url)
                    param_idx += 1
                
                # Add edit tracking
                event_updates.append(f"last_edited_by = ${param_idx}")
                event_params.append(user_email)
                param_idx += 1
                event_updates.append("last_edited_at = NOW()")
                
                if event_updates:
                    event_params.append(poster_id)
                    query = f"""
                        UPDATE events 
                        SET {', '.join(event_updates)}
                        WHERE poster_id = ${param_idx}
                    """
                    await conn.execute(query, *event_params)
                
                # Update posters table
                poster_updates = []
                poster_params = []
                poster_param_idx = 1
                
                if request.ticketing_url is not None:
                    poster_updates.append(f"ticketing_url = ${poster_param_idx}")
                    poster_params.append(request.ticketing_url)
                    poster_param_idx += 1
                
                if poster_updates:
                    poster_updates.append(f"last_edited_by = ${poster_param_idx}")
                    poster_params.append(user_email)
                    poster_param_idx += 1
                    poster_updates.append("last_edited_at = NOW()")
                    poster_params.append(poster_id)
                    
                    query = f"""
                        UPDATE posters 
                        SET {', '.join(poster_updates)}
                        WHERE poster_id = ${poster_param_idx}
                    """
                    await conn.execute(query, *poster_params)
                
                # Handle venue lookup if venue_name, venue_address, or venue_place_id provided
                if request.venue_place_id or request.venue_name or request.venue_address:
                    venue_data = await lookup_and_update_venue(
                        poster_id, 
                        request.venue_name or "", 
                        request.venue_address or "", 
                        conn,
                        place_id=request.venue_place_id
                    )
                    
                    # Update events.location with formatted address if available
                    if venue_data and venue_data.get('address'):
                        await conn.execute("""
                            UPDATE events 
                            SET location = $1
                            WHERE poster_id = $2
                        """, venue_data['address'], poster_id)
                    elif request.venue_name:
                        # Fallback to venue name if no address found
                        await conn.execute("""
                            UPDATE events 
                            SET location = $1
                            WHERE poster_id = $2
                        """, request.venue_name, poster_id)
                
                # Handle performers - support both simple strings and rich performer objects
                if request.performers_add:
                    performer_names = []
                    for performer in request.performers_add:
                        # Handle both dict (rich data) and string (simple name)
                        if isinstance(performer, dict):
                            name = performer.get('name', '').strip()
                            if not name:
                                continue
                            
                            entity_type = performer.get('entity_type', 'Performer')
                            description = performer.get('description')
                            
                            # Build social_media dict
                            social_media = {}
                            if performer.get('instagram_url'):
                                social_media['instagram'] = {'url': performer['instagram_url']}
                            if performer.get('facebook_url'):
                                social_media['facebook'] = {'url': performer['facebook_url']}
                            if performer.get('website_url'):
                                social_media['website'] = {'url': performer['website_url']}
                            
                            # Build spotify dict if URL provided
                            spotify = None
                            if performer.get('spotify_url'):
                                spotify = {'url': performer['spotify_url']}
                            
                            # Insert or update entity with full data
                            await conn.execute("""
                                INSERT INTO entities (
                                    poster_id, name, entity_type, confidence,
                                    description, social_media, spotify
                                ) VALUES ($1, $2, $3, 0.9, $4, $5::jsonb, $6::jsonb)
                                ON CONFLICT (poster_id, name, entity_type) DO UPDATE
                                SET description = $4, 
                                    social_media = $5::jsonb,
                                    spotify = $6::jsonb
                            """, poster_id, name, entity_type, description, 
                                json.dumps(social_media) if social_media else None,
                                json.dumps(spotify) if spotify else None)
                            
                            performer_names.append(name)
                        elif isinstance(performer, str):
                            # Simple string name
                            name = performer.strip()
                            if not name:
                                continue
                            # Insert into entities table
                            await conn.execute("""
                                INSERT INTO entities (
                                    poster_id, name, entity_type, confidence
                                ) VALUES ($1, $2, 'Performer', 0.9)
                                ON CONFLICT (poster_id, name, entity_type) DO NOTHING
                            """, poster_id, name)
                            performer_names.append(name)
                    
                    # Update events.performers array
                    if performer_names:
                        await conn.execute("""
                            UPDATE events 
                            SET performers = array(
                                SELECT DISTINCT unnest(performers || $1)
                            )
                            WHERE poster_id = $2
                        """, performer_names, poster_id)
                
                if request.performers_remove:
                    # Remove from entities
                    await conn.execute("""
                        DELETE FROM entities 
                        WHERE poster_id = $1 
                        AND name = ANY($2)
                        AND entity_type = 'Performer'
                    """, poster_id, request.performers_remove)
                    
                    # Update events.performers array
                    for name in request.performers_remove:
                        await conn.execute("""
                            UPDATE events 
                            SET performers = array_remove(performers, $1)
                            WHERE poster_id = $2
                        """, name, poster_id)
        
        logger.info(f"✅ Updated poster {poster_id} by {user_email}")
        return JSONResponse(content={"status": "success", "poster_id": poster_id})
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating poster: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update poster: {str(e)}")


@router.post("/api/poster/{poster_id}/replace-image")
async def replace_poster_image(
    poster_id: str,
    file: UploadFile = File(...),
    user_email: str = Depends(verify_auth_token)
):
    """
    Replace poster image while keeping all event data intact.
    
    @type poster_id: str
    @param poster_id: UUID of the poster
    
    @type file: UploadFile
    @param file: New image file
    
    @type user_email: str
    @param user_email: User email from auth token
    
    @rtype: JSONResponse
    @return: New poster URL
    """
    try:
        # Verify ownership
        can_edit = await db.verify_poster_ownership(poster_id, user_email)
        if not can_edit:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to edit this poster"
            )
        
        # Validate file type
        if not file.content_type or not file.content_type.startswith('image/'):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type: {file.content_type}. Must be image."
            )
        
        # Read file content
        content = await file.read()
        
        # Store new image (reuse storage backend from ingestion)
        from apps.ingestion.core.storage import get_storage_backend
        import tempfile
        import hashlib
        
        # Create temp file
        suffix = Path(file.filename).suffix or '.jpg'
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir='/tmp')
        temp_file.write(content)
        temp_file.close()
        
        try:
            # Generate new file path (keep same structure)
            embedding_hash = hashlib.md5(content).hexdigest()[:8]
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{embedding_hash}{suffix}"
            destination_key = f"accepted/{filename}"
            
            # Store using storage backend
            storage_backend = get_storage_backend()
            new_file_path = storage_backend.store_file(temp_file.name, destination_key)
            
            # Update database
            async with db.pool.acquire() as conn:
                await conn.execute("""
                    UPDATE posters 
                    SET file_path = $1,
                        last_edited_by = $2,
                        last_edited_at = NOW()
                    WHERE poster_id = $3
                """, new_file_path, user_email, poster_id)
            
            # Generate signed URL
            poster_url = db.get_signed_url(new_file_path)
            
            logger.info(f"✅ Replaced image for poster {poster_id} by {user_email}")
            return JSONResponse(content={
                "status": "success",
                "poster_id": poster_id,
                "poster_url": poster_url
            })
            
        finally:
            # Clean up temp file
            import os
            if os.path.exists(temp_file.name):
                os.unlink(temp_file.name)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error replacing image: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to replace image: {str(e)}")
