import { useParams } from '@solidjs/router';
import type { ArtistCredit } from '@/types/event';
import { fetchArtistProfile } from '@/lib/api/creators';
import CreatorProfilePage, { type CreatorProfileData } from './CreatorProfilePage';

function Artist() {
  const params = useParams();

  const fetchProfile = async (
    artistSlug: string,
    limit: number
  ): Promise<CreatorProfileData<ArtistCredit>> => {
    const response = await fetchArtistProfile(artistSlug, { limit });
    return {
      creator: response.artist,
      events: response.events,
      count: response.count,
    };
  };

  return (
    <CreatorProfilePage
      param={() => params.artistSlug}
      fetchProfile={fetchProfile}
      label="Artist"
      name={(artist) => artist?.name ?? null}
      subtitle="Artwork credits across Local Pulse."
      sectionTitle="Credited posters"
      emptyMessage="No credited posters yet."
      countLabel="posters"
      notFoundMessage="Artist not found"
      genericErrorMessage="Unable to load artist profile"
    />
  );
}

export default Artist;
