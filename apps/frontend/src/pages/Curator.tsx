import { useParams } from '@solidjs/router';
import type { CuratorProfile } from '@/types/event';
import { fetchCuratorProfile } from '@/lib/api/creators';
import CreatorProfilePage, { type CreatorProfileData } from './CreatorProfilePage';

function Curator() {
  const params = useParams();

  const fetchProfile = async (
    curatorId: string,
    limit: number
  ): Promise<CreatorProfileData<CuratorProfile>> => {
    const response = await fetchCuratorProfile(curatorId, { limit });
    return {
      creator: response.curator,
      events: response.events,
      count: response.count,
    };
  };

  return (
    <CreatorProfilePage
      param={() => params.curatorId}
      fetchProfile={fetchProfile}
      label="Curator"
      name={(curator) => curator?.display_name ?? null}
      avatarUrl={(curator) => curator?.avatar_url ?? null}
      subtitle="Curating events on Local Pulse."
      sectionTitle="Curated posters"
      emptyMessage="No curated posters yet."
      countLabel="events"
      notFoundMessage="Curator not found"
      genericErrorMessage="Unable to load curator profile"
    />
  );
}

export default Curator;
