import type { JSX } from 'solid-js';
import CityList from '@/components/CityList';
import type { CityContextOption } from '@/utils/cityContext';
import ModalShell from '@/components/ui/ModalShell';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';

interface CityPickerModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  options: CityContextOption[];
  activeCitySlug: string | null;
  onSelectCity: (slug: string | null) => void;
}

function CityPickerModal(props: CityPickerModalProps): JSX.Element {
  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'sm',
      mobileSheet: true,
      scrollable: true,
    });

  const handleSelect = (slug: string | null) => {
    props.onSelectCity(slug);
    props.onOpenChange(false);
  };

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="px-6 pt-4 pb-2">
        <CityList
          options={props.options}
          activeCitySlug={props.activeCitySlug}
          onSelectCity={handleSelect}
          showSearch
          autoFocus
        />
      </div>
    </ModalShell>
  );
}

export default CityPickerModal;
